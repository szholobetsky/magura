"""The image of a term: the code names that carry it, and the files that define and use them.

A term matches a code name when every word of the term is a subword of the name
(`identifier` -> IdentifierSegment, naked_identifier, quoted_identifiers_policy;
`min-alias-length` -> min_alias_length). Plurals are folded (identifiers -> identifier).
The score of a match is how much of the name the term covers (min_alias_length for
`min-alias-length` = 1.0; quoted_identifiers_policy for `identifier` = 1/3).
"""
import math
import re

from .codemap import split_identifier


def stem(word):
    """Fold a plain English plural: identifiers -> identifier, aliases -> alias, classes -> class."""
    w = word.lower()
    if len(w) > 4 and w.endswith("ses") and not w.endswith("sses"):
        return w[:-2]
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def words(text):
    return [stem(w) for w in split_identifier(text)]


class Match:
    def __init__(self, name, score, via, definers, users):
        self.name, self.score, self.via = name, score, via
        self.definers, self.users = sorted(definers), sorted(users - definers)

    def to_dict(self):
        return {"name": self.name, "score": round(self.score, 3), "via": self.via,
                "defined_in": self.definers, "used_in": self.users}


def image(term, codemap, synonyms=()):
    """Code names carrying the term or one of its synonyms, best covered first."""
    forms = [(term, set(words(term)))] + [(s, set(words(s))) for s in synonyms]
    forms = [(label, ws) for label, ws in forms if ws]
    out = []
    for name in codemap.names():
        nw = words(name)
        if not nw:
            continue
        best = None
        for label, ws in forms:
            if ws <= set(nw):
                score = len(ws) / len(nw)
                if best is None or score > best[0]:
                    best = (score, label)
        if best:
            out.append(Match(name, best[0], best[1], codemap.definers.get(name, set()),
                             codemap.users.get(name, set())))
    n = max(1, len(codemap.files))
    out.sort(key=lambda m: (-m.score * idf(codemap, m.name, n), m.name))
    return out


def idf(codemap, name, n=None):
    """Rarer names say more: log(N / files that define or use the name)."""
    n = n or max(1, len(codemap.files))
    return math.log(1 + n / max(1, codemap.file_count(name)))


_STOP = {"the", "an", "of", "to", "in", "and", "or", "for", "is", "it", "on", "by", "with", "that", "than",
         "this", "be", "as", "at", "new", "add", "make", "use", "get", "set", "all", "any", "one", "more"}


def task_terms(task, terms):
    """Glossary terms the task text holds: every word of the term among the task's words."""
    tw = set(words(task))
    found, forms = [], set()
    for t in terms:
        ws = frozenset(words(t.name))
        # identifier / identifiers are one term once plurals fold: the first article only
        if ws and ws <= tw and not ws <= _STOP and ws not in forms:
            forms.add(ws)
            found.append(t)
    # a term inside a longer matched term adds nothing of its own (rule < lint rule)
    names = {t.name: set(words(t.name)) for t in found}
    return [t for t in found if not any(o != t.name and names[t.name] < ws for o, ws in names.items())]


def expand_terms(task, gdir, top=8, min_score=0.0, timeout=180):
    """The glossary terms nearest to the task by meaning: simargl's search over the glossary's
    own index (<glossary>/.simargl, project "glossary" — built with the glossary, as alkonost
    builds it; Magura reads it, never builds it). [(term, score)]; [] without an index.
    "longer than 8 characters" has no word of `min-alias-length`, but its meaning is near."""
    import json
    import os
    import subprocess
    store = os.path.join(gdir, ".simargl")
    if not os.path.isdir(os.path.join(store, "glossary")):
        return []
    cmd = ["simargl", "search", "-", "--mode", "file", "--format", "json", "--project", "glossary",
           "--store-dir", store, "--top-n", str(top * 4), "--top-k", str(top * 4)]
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    try:
        r = subprocess.run(cmd, input=task, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, cwd=gdir, env=env)
        data = json.loads(r.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []
    out = []
    for f in data.get("files") or []:
        p = (f.get("path") or "").replace("\\", "/").lstrip("./")
        if "/" in p or not p.endswith(".md") or p.startswith("_") or p in ("glossary.md", "_contents.md"):
            continue                                   # an article at the top of the glossary only
        score = float(f.get("score") or 0)
        if score >= min_score:
            out.append((p[:-3], round(score, 4)))
        if len(out) >= top:
            break
    return out


def search(task, terms, codemap, top=20, per_term=30, expanded=(), expanded_weight=0.5):
    """Task text -> glossary terms -> their images -> files, best first, each with why.
    expanded: [(term, score)] from expand_terms — terms near the task by meaning, not by its
    words; they count expanded_weight of a term the task names."""
    n = max(1, len(codemap.files))
    scores, why = {}, {}
    matched = task_terms(task, terms)
    by_name = {t.name: t for t in terms}
    weight = {t.name: 1.0 for t in matched}
    forms = {frozenset(words(t.name)) for t in matched}
    for name, _ in expanded:
        t = by_name.get(name)
        if t and frozenset(words(name)) not in forms:
            forms.add(frozenset(words(name)))
            matched.append(t)
            weight[name] = expanded_weight
    for t in matched:
        for m in image(t.name, codemap, t.synonyms)[:per_term]:
            w = m.score * idf(codemap, m.name, n) * weight[t.name]
            for f, how in [(f, "defines") for f in m.definers] + [(f, "uses") for f in m.users]:
                scores[f] = scores.get(f, 0.0) + w
                why.setdefault(f, []).append((w, t.name, m.name, how))
    ranked = sorted(scores, key=lambda f: -scores[f])[:top]
    return matched, [(f, scores[f], sorted(why[f], reverse=True)[:3]) for f in ranked]
