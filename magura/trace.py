"""The way of one field through the layers (MAGURA.md §4, §5, §13): its mentions by layer and
kind, and the arrows inside a line — the names its value goes into (severity ->
userSeverity) and comes from. Arrows between files and through the database come later.
"""
import re
from collections import Counter, defaultdict

from .codemap import split_identifier
from .layers import ORDER, load_rules
from .mentions import classify_name, mentions

KINDS = ["definition", "copy", "transform", "consume", "output", "unknown"]


def _decap(name):
    return name[:1].lower() + name[1:] if name else name


def _accessor_target(name):
    m = re.match(r"(?:get|set|is|with|has)([A-Z]\w*)$", name)
    return _decap(m.group(1)) if m else name


def arrows_of(m, field):
    """The arrows a copy or transform line draws: [(from, to)] — names, not files."""
    s, out = m["text"], []
    if m["kind"] not in ("copy", "transform"):
        return out
    for setter, rhs in re.findall(r"\.(?:set|with|put)(\w+)\(([^;]*)", s):
        to = _decap(setter)
        srcs = [_accessor_target(t) for t in re.findall(r"[A-Za-z_]\w*", rhs)
                if classify_name(_accessor_target(t), field)]
        for src in dict.fromkeys(srcs):
            if src != to:
                out.append((src, to))
    a = re.match(r"^(?:[\w<>\[\]., ]+\s+)?(?:this\.)?(\w+)\s*=[^=](.*)", s)
    if a:
        to = a.group(1)
        srcs = [_accessor_target(t) for t in re.findall(r"[A-Za-z_]\w*", a.group(2))
                if classify_name(_accessor_target(t), field)]
        for src in dict.fromkeys(srcs):
            if src != to:
                out.append((src, to))
    for col, alias in re.findall(r"\b(?:\w+\.)?(\w+)\s+as\s+(\w+)", s, re.I):
        if col.lower() != alias.lower() and (classify_name(col, field) or classify_name(alias, field)):
            out.append((col, alias))
    return out


def trace(root, field, include_tests=False, scope=None, between=True):
    ms = mentions(root, field, load_rules(root), include_tests, scope)
    files_arrows, bridges = [], []
    if between and ms:
        from .arrows import arrows_between, history_bridges
        from .triangulate import find_sources
        files_arrows = arrows_between(root, ms)
        import os
        from .codemap import find_map
        mp = find_map(root)
        d3 = os.path.join(os.path.dirname(mp), "map_d3.txt") if mp else ""   # a depth-3 map beside it: calls resolved
        if os.path.isfile(d3):
            from .arrows import map_arrows
            from .codemap import CodeMap
            from .arrows import confirmed_by_import
            seen = {(a["from"], a["to"]) for a in files_arrows}
            mentioned = {m["file"] for m in ms}
            # svitovyd resolves a common name to one definer (every .severity() -> Impact.java):
            # a map arrow stays only when the caller imports the target's class or shares its package
            from .mentions import core_words
            # only the lines naming the field; a stem's last letter may change in the text
            # (severity -> severities), so it is dropped
            needles = [w[:-1] if len(w) > 4 else w for w in core_words(field)]
            files_arrows += [a for a in map_arrows(CodeMap.load(d3, needles), field, mentioned)
                             if (a["from"], a["to"]) not in seen and confirmed_by_import(root, a)]
        gdir = find_sources(root).get("gamayun")
        if gdir:
            bridges = history_bridges(sorted({m["file"] for m in ms}), gdir)
    table = Counter((m["layer"], m["kind"]) for m in ms)
    arrows = Counter()
    where = defaultdict(list)
    for m in ms:
        for a in arrows_of(m, field):
            arrows[a] += 1
            where[a].append(f"{m['file']}:{m['line']}")
    related = Counter(n for m in ms for n in m["related"])
    return {"field": field, "mentions": ms, "table": table, "arrows": arrows, "arrow_where": where,
            "related": related, "files": len({m["file"] for m in ms}),
            "file_arrows": files_arrows, "bridges": bridges,
            "layer_of": {m["file"]: m["layer"] for m in ms}}


def verdict(t):
    """Is the field used? Defined and carried only, never consumed nor output: a candidate for a
    person, not a sentence (MAGURA.md §10) — the KYC weight."""
    used = sum(t["table"][(L, k)] for L in ORDER for k in ("consume", "output"))
    if not t["mentions"]:
        return "no mention found"
    if used:
        return f"used: {used} line(s) consume or output it"
    return "written only: defined and carried, never consumed nor output - a candidate for a person to check"


def format_text(t, lines=4):
    out = [f"{t['field']}: {len(t['mentions'])} mention(s) in {t['files']} file(s) - {verdict(t)}", ""]
    out.append(f"{'layer':10}" + "".join(f"{k:>11}" for k in KINDS))
    for L in ORDER:
        if any(t["table"][(L, k)] for k in KINDS):
            out.append(f"{L:10}" + "".join(f"{t['table'][(L, k)]:>11}" for k in KINDS))
    pri = {"definition": 0, "consume": 1, "transform": 2, "output": 3, "copy": 4, "unknown": 5}
    for L in ORDER:
        rows = sorted((m for m in t["mentions"] if m["layer"] == L), key=lambda m: (pri[m["kind"]], m["file"]))
        if rows:
            out.append(f"\n[{L}]")
            for m in rows[:lines]:
                out.append(f"  {m['kind']:10} {m['file']}:{m['line']}  {m['text'][:110]}")
            if len(rows) > lines:
                out.append(f"  ... {len(rows) - lines} more")
    if t["arrows"]:
        out.append("\nThe value goes into other names (inside a line):")
        for (a, b), n in t["arrows"].most_common(12):
            out.append(f"  {a} -> {b}   x{n}   e.g. {t['arrow_where'][(a, b)][0]}")
    if t.get("file_arrows"):
        from .arrows import layer_flow
        flow = layer_flow(t["file_arrows"], t["layer_of"])
        out.append(f"\nBetween files: {len(t['file_arrows'])} arrow(s); from layer to layer:")
        for (a, b), n in sorted(flow.items(), key=lambda x: (ORDER.index(x[0][0]) if x[0][0] in ORDER else 99,
                                                             -x[1])):
            out.append(f"  {a:10} -> {b:10} {n}")
        out.append("Strongest:")
        for x in sorted(t["file_arrows"], key=lambda x: -len(x["at"]))[:10]:
            out.append(f"  {x['from']}  ->  {x['to']}   {x['how']}, {len(x['at'])} line(s)")
    if t.get("bridges"):
        out.append(f"\nChanged together by past tasks (gamayun, no direction): {len(t['bridges'])} pair(s)")
        for b in t["bridges"][:8]:
            out.append(f"  {b['a']}  ~  {b['b']}   n={b['n']} g2={b['g2']}")
    if t["related"]:
        out.append("\nRelated names (more words around it, not counted above): "
                   + ", ".join(f"{n} x{c}" for n, c in t["related"].most_common(10)))
    return "\n".join(out)
