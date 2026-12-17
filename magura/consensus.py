"""The consensus of any of six sources: simargl (vectors of past tasks and code), gamayun
(statistics of the history), svitovyd (the code map), bm25 (svitovyd's word index: the whole text
of the code, comments too), the glossary (Magura's own: task -> glossary terms -> their images in
the code) and boyan (the project's vocabulary).

Each source ranks files for the task on its own; the lists are merged by reciprocal rank
fusion with equal weights (k = 60, simrgl exp10). A file only one
source found sinks below what two sources half agree on — so besides the fused list every
source's own best files that the fused top does not hold are given apart ("singles"): with
the fused top 10 and 3 singles a source, sqlfluff's new-rule task got 5 of the 6 files a rule
needs in 22 (simrgl exp15.1), the registration file only through the glossary.

Every source is optional (the tool installed and its index in the folder); without simargl
nothing needs Ollama or an embedding model. The ranked recommendation sets of the sources are
compared and fused into one consensus. 1bcoder's /search_code calls `magura consensus`.
"""
from __future__ import annotations

import json
import os
import re
import time
from collections import defaultdict
from pathlib import Path

TRI_K = 60
HUB_SHARE = 0.01        # a file changed by >= 1 % of past tasks is a companion of many changes (exp11)
SOURCES = ("simargl", "gamayun", "svitovyd", "bm25", "glossary", "boyan")
_onto_cache = {}


def hidden(path):
    """A path with a part starting with a dot (.github/workflows/x.yml, .pre-commit-config.yaml):
    left out by every tool of the pantheon — a dot means "not the project's content"."""
    return any(p.startswith(".") and p not in (".", "..") for p in str(path).replace("\\", "/").split("/"))


def _norm(p):
    return str(p).replace("\\", "/").strip()


# ── the sources of a folder ───────────────────────────────────────────────────

def find_sources(root=".", store_dir=".simargl"):
    """What a project folder has: {"store", "project", "gamayun", "map", "glossary", "notes"}."""
    root = Path(root).resolve()
    out = {"store": None, "project": None, "gamayun": None, "map": None, "bm25": None, "glossary": None, "boyan": None,
           "notes": []}
    st = Path(store_dir) if os.path.isabs(store_dir) else root / store_dir
    if st.is_dir():
        idx = sorted(d.name for d in st.iterdir() if (d / "meta.json").is_file() and (d / "units.int8").is_file())
        if idx:
            out["store"], out["project"] = str(st), ("default" if "default" in idx else idx[0])
            if len(idx) > 1:
                out["notes"].append(f"simargl: {len(idx)} task indexes, using '{out['project']}'")
    gd = root / ".gamayun"
    if gd.is_dir():
        cands = sorted(d for d in gd.iterdir() if (d / "triples.txt").is_file())
        if cands:
            def from_tasks(d):
                try:
                    return not (json.loads((d / "source.json").read_text(encoding="utf-8")) or {}).get("files")
                except (OSError, ValueError, AttributeError):
                    return False
            pick = next((d for d in cands if from_tasks(d)), cands[0])
            out["gamayun"] = str(pick)
            if len(cands) > 1:
                out["notes"].append(f"gamayun: {len(cands)} projects, using '{pick.name}'")
    if not out["gamayun"]:
        out["gamayun"] = _registered_gamayun(root)
    from .codemap import find_map
    out["map"] = find_map(root)                    # <root>/.svitovyd/<name>/map.txt
    sd = root / ".svitovyd"
    if sd.is_dir():                                # .svitovyd/<name>/bm25.db: the one named like the folder first
        dbs = sorted(d / "bm25.db" for d in sd.iterdir() if (d / "bm25.db").is_file())
        if (sd / "bm25.db").is_file():             # beside a map written before the rule
            dbs.append(sd / "bm25.db")
        if dbs:
            out["bm25"] = str(next((p for p in dbs if p.parent.name == root.name), dbs[0]))
    gl = root / ".1bcoder" / "glossary"
    if gl.is_dir():
        dirs = sorted(d for d in gl.iterdir() if d.is_dir())
        if dirs:
            out["glossary"] = str(dirs[0])
            if len(dirs) > 1:
                out["notes"].append(f"glossary: {len(dirs)} glossaries, using '{dirs[0].name}'")
    bd = root / ".boyan"
    if bd.is_dir():
        dirs = sorted(d for d in bd.iterdir() if (d / "meta.json").is_file())
        if dirs:
            out["boyan"] = str(dirs[0])
            if len(dirs) > 1:
                out["notes"].append(f"boyan: {len(dirs)} indexes, using '{dirs[0].name}'")
    return out


def _registered_gamayun(root):
    """A gamayun project kept outside the folder (the first ones live in ~/.gamayun/<name>),
    found through gamayun's registry: its source.json names this folder as its repo (built from
    tasks) or as its files. One built from tasks first. None when there is none."""
    reg = Path(os.environ.get("GAMAYUN_HOME") or Path.home() / ".gamayun") / "projects.json"
    try:
        projects = json.loads(reg.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    hits = []
    for info in projects.values():
        d = Path(info.get("dir", ""))
        try:
            src = json.loads((d / "source.json").read_text(encoding="utf-8")) or {}
        except (OSError, ValueError):
            continue
        for key in ("repo", "files"):
            if src.get(key) and Path(src[key]).resolve() == root and (d / "triples.txt").is_file():
                hits.append((key != "repo", str(d)))
    return sorted(hits)[0][1] if hits else None


# ── one source each ───────────────────────────────────────────────────────────

def past_tasks(units, top=2, width=60):
    """{file: "6007 MariaDB: Add ... | 7882 ..."} - the past tasks nearest to the query that changed the file (simargl's
    units, nearest first): why simargl names it. A title ends where the description's markup begins, else at width."""
    out = {}
    for u in units or []:
        s = " ".join(re.split(r"<!--|###|[\r\n]", str(u.get("text_preview") or ""), maxsplit=1)[0].split())
        s = s if len(s) <= width else s[:width].rsplit(" ", 1)[0] + "..."
        uid = str(u.get("unit_id") or "")
        line = f"{uid[:8] if u.get('unit_type') == 'commit' else uid} {s}".strip()
        for f in dict.fromkeys(_norm(x) for x in u.get("files") or []):
            if line and len(out.setdefault(f, [])) < top:
                out[f].append(line)
    return {f: " | ".join(v) for f, v in out.items()}


def _simargl(q, store, project, k, mode="task", sort="freq", top_k=10):
    from simargl.searcher import search as do_search
    res = do_search(q, mode=mode or "task", sort=sort or "freq", top_n=k, top_k=top_k, project_id=project,
                    store_dir=store)
    why = past_tasks(res.get("units"))
    return [{"file": _norm(f["path"]), "score": round(float(f.get("score") or 0), 4), "why": why.get(_norm(f["path"]), "")}
            for f in res["files"] if f["path"] and f["path"] != "unknown"]   # the no-path placeholder


def _gamayun(q, gdir, k):
    from gamayun.onto import Onto
    from gamayun import pipeline
    path = Path(gdir) / "triples.txt"
    if not path.is_file():
        raise FileNotFoundError(f"no gamayun ontology in {gdir}")
    key, mtime = str(path.resolve()), path.stat().st_mtime
    hit = _onto_cache.get(key)
    if not hit or hit[0] != mtime:
        hit = (mtime, Onto(path))
        _onto_cache[key] = hit
    params = pipeline.DEFAULT_PARAMS
    pj = Path(gdir) / "params.json"
    if pj.is_file():
        p = json.loads(pj.read_text(encoding="utf-8"))
        params = {"module": p["module"], "file": p["file"]}
    res = hit[1].query(q).search(params, k)
    return [{"file": _norm(f["target"]), "score": f.get("score"),
             "why": ", ".join(e["term"] for e in f.get("evidence", [])[:4])} for f in res["files"]]


def _svitovyd(q, mp, k, words):
    from svitovyd import graph as G
    r = G.files_for_text(G.load(mp), q, k)
    words.extend(r.get("words") or [])
    return [{"file": x["file"], "score": x.get("score"), "why": ", ".join(x["names"])} for x in r["files"]]


def _bm25(q, db, k):
    from svitovyd.bm25 import search
    return [{"file": x["file"], "score": x["score"], "why": ", ".join(x["words"][:6])} for x in search(db, q, k)["files"]]


def _glossary(q, gloss, mp, k, expand=0):
    from . import glossary as gl
    from .codemap import CodeMap
    from .image import expand_terms, search
    near = expand_terms(q, gloss, expand) if expand else []
    terms, files = search(q, gl.load(gloss), CodeMap.load(mp), k, expanded=near)
    return [{"file": f, "score": round(s, 3), "why": ", ".join(f"{t} -> {n}" for _, t, n, _ in why[:2])}
            for f, s, why in files]


BOYAN_WORDS_MODE = "vote"   # boyan's words: the D-masks guesses + the rare RM3 words of the nearest past tasks
BOYAN_WORDS = 20            # simrgl exp17.16: 402 gold files in the top 10 vs 393 with 10 D-masks words (n.s.)


def _boyan(q, d, k):
    """boyan's answer: {"files", "names", "words"} — the vocabulary's names from the query as is, their
    files (the fifth source) and the project's words for the query: BOYAN_WORDS_MODE, BOYAN_WORDS of them
    (an index without tasks.db: boyan gives its 10 D-masks words; simrgl exp17.8 D1, exp17.16)."""
    from boyan.search import open_index
    ix = open_index(d)
    try:
        return ix.search(q, k=k, words_mode=BOYAN_WORDS_MODE, top_words=BOYAN_WORDS)
    except TypeError:                                    # a boyan before words_mode (2026-12-06): its D-masks words
        return ix.search(q, k=k)


def _fuse(lists, k=TRI_K):
    score, ranks = defaultdict(float), defaultdict(dict)
    for tool, files in lists.items():
        for r, f in enumerate(files, 1):
            score[f] += 1.0 / (k + r)
            ranks[f][tool] = r
    order = sorted(score, key=lambda f: -score[f])
    return [{"file": f, "score": round(score[f], 5), "ranks": ranks[f], "tools": len(ranks[f])} for f in order]


# ── consensus ─────────────────────────────────────────────────────────────

STEP = {"simargl": "similar past tasks (embedding)", "gamayun": "the ontology of the task history",
        "svitovyd": "code names (the map)", "bm25": "words of the whole code", "glossary": "glossary terms -> code names"}


def consensus(query, root=".", tools=None, k=50, top=10, singles=3, sources=None, expand=0,
                mode="task", sort="freq", top_k=10, errors=None, drop_gone=True, root_given=True, words=True):
    """Any of the six sources on one task, fused, plus each source's singles.

    boyan (the project's vocabulary, its own tool) answers first: its files are the fifth list, and
    its words for the query (D-masks guesses + rare RM3 words, BOYAN_WORDS of them) are appended to the
    query the other sources get (words=False: the query as typed). simrgl exp17.8: a newcomer's paraphrases 119 -> 144
    gold files in the fused top 10 (21 / 5, p = 0.002); the developers' own text 141 -> 145, no harm.

    bm25 (svitovyd bm25 index): simrgl exp21.11, 264 tasks of three projects x 3 texts: 697 -> 740 gold files in
    the fused top 10 (69 tasks better, 30 worse, p = 0.0001); the gain is on the two big ones, sqlfluff even.

    tools: names to use (default: every source the folder has). sources: find_sources(root)
    or the caller's own. mode / sort / top_k: simargl's search. errors: a source the caller
    could not resolve, reported with the others. drop_gone: a path the history remembers but
    the folder no longer has is left out (True) or kept and marked "gone" (False — simargl's
    web UI and JSON); root_given=False: "gone" is read from the svitovyd map, not the disk.

    Returns {"tools": {name: [{file, score, why, now?}]}, "errors", "times", "identifiers",
    "fused": [{file, score, ranks, tools, share?, was?, gone?}], "top", "overlap", "moved",
    "singles": {name: [file]}, "candidates": [file], "used", "notes", "boyan": {names, words} | None}.
    A source that fails is reported in "errors" and the others still answer."""
    q = (query or "").strip()
    if not q:
        raise ValueError("type a task: a title and a description")
    src = sources or find_sources(root)
    want = list(tools) if tools else list(SOURCES)
    out, errors, times, ids = {}, dict(errors or {}), {}, []
    # boyan first: the others are asked in the project's words too
    b_run = src.get("remote_boyan") or ((lambda q_, k_: _boyan(q_, src["boyan"], k_)) if src.get("boyan") else None)
    boyan, q0 = None, q
    from . import progress
    has = {"boyan": b_run, "simargl": src.get("store") and src.get("project"), "gamayun": src.get("gamayun"),
           "svitovyd": src.get("map"), "bm25": src.get("bm25"), "glossary": (src.get("glossary") or src.get("remote_glossary")) and src.get("map")}
    progress.total(sum(1 for n in want if has.get(n) or n in (src.get("remote") or {})) + 1)   # + the fusion
    if "boyan" in want and b_run:
        progress.step("boyan: the project's names and words")
        t0 = time.time()
        try:
            boyan = b_run(q0, k)
            out["boyan"] = boyan.get("files") or []
            if words and boyan.get("words"):
                q = q0 + "\n" + " ".join(boyan["words"])
        except ImportError as e:
            errors["boyan"] = f"not installed ({e.name or e})"
        except Exception as e:
            errors["boyan"] = str(e)
        times["boyan"] = round(time.time() - t0, 2)
    words = ids                                          # from here: the identifiers svitovyd matched
    runners = {
        "simargl": (src.get("store") and src.get("project"),
                    lambda: _simargl(q, src["store"], src["project"], k, mode, sort, top_k)),
        "gamayun": (src.get("gamayun"), lambda: _gamayun(q, src["gamayun"], k)),
        "svitovyd": (src.get("map"), lambda: _svitovyd(q, src["map"], k, words)),
        "bm25": (src.get("bm25"), lambda: _bm25(q, src["bm25"], k)),
        "glossary": (src.get("glossary") and src.get("map"), lambda: _glossary(q, src["glossary"], src["map"], k, expand)),
        "boyan": (b_run, None),                          # answered above
    }
    # a remote project (remote.py): the tools' web UIs on other devices answer instead
    for name, fn in (src.get("remote") or {}).items():
        runners[name] = (True, lambda fn=fn: fn(q, k, mode, sort, top_k, words))
    if src.get("remote_glossary"):
        runners["glossary"] = (True, lambda: _glossary(q, *src["remote_glossary"](), k, expand))
    for name in want:
        if name in out or name in errors:
            continue
        if name not in runners:
            errors[name] = "unknown source"
            continue
        have, run = runners[name]
        if not have:
            if tools and name not in errors:       # asked for by name: say why it is missing
                errors[name] = "not saved for this remote project" if src.get("remote_name") else "not in this folder"
            continue
        progress.step(f"{name}: {STEP.get(name, 'its files')}")
        t0 = time.time()
        try:
            out[name] = run()
        except ImportError as e:
            errors[name] = f"not installed ({e.name or e})"
        except Exception as e:
            errors[name] = str(e)
        times[name] = round(time.time() - t0, 2)
    if not out and not errors:
        raise ValueError("no source in this folder (.simargl, .gamayun, .svitovyd, .1bcoder/glossary, .boyan)")
    # no source answered but some failed: an empty answer that says why (as simargl's own did)
    progress.step("fusing the lists (moved and gone files, companions)")
    rootp = Path(root)
    on_disk = lambda f: (rootp / f).is_file()
    # history remembers paths as they were: a path gone from today's code is read as the one
    # file of the same name the map has, if there is exactly one (a moved file)
    moved, now = {}, None
    if src.get("map"):
        from .codemap import CodeMap
        now = CodeMap.load(src["map"]).files
        by_name = defaultdict(list)
        for f in now:
            by_name[f.rsplit("/", 1)[-1]].append(f)
        for v in out.values():
            for x in v:
                f = x["file"]
                if f not in now and not (root_given and on_disk(f)):
                    cand = by_name.get(f.rsplit("/", 1)[-1], [])
                    if len(cand) == 1:
                        moved[f] = x["now"] = cand[0]

    def gone(f):
        return (not on_disk(f)) if root_given else (now is not None and f not in now)

    lists = {}
    for t, v in out.items():
        seen, lst = set(), []
        for x in v:
            f = moved.get(x["file"], x["file"])
            if hidden(f):                              # .github/... — no dot path in any tool
                continue
            if f not in seen and not (drop_gone and gone(f)):
                seen.add(f)
                lst.append(f)
        lists[t] = lst
    fused = _fuse(lists)
    was = defaultdict(set)
    for old, new in moved.items():
        was[new].add(old)
    for x in fused:
        if was.get(x["file"]):
            x["was"] = sorted(was[x["file"]])
        if not drop_gone and gone(x["file"]):
            x["gone"] = True
    # companions: files that change with a large share of all tasks — often right, rarely the
    # core of the change: marked, never dropped (simrgl exp11)
    cached = _onto_cache.get(str((Path(src["gamayun"]) / "triples.txt").resolve())) if src.get("gamayun") else None
    if cached and "gamayun" in out:
        O = cached[1]
        if O.N:
            for x in fused:
                n = max([O.count["file"].get(p, 0) for p in [x["file"]] + x.get("was", [])])
                if n / O.N >= HUB_SHARE:
                    x["share"] = round(n / O.N, 3)
    head = [x["file"] for x in fused if not x.get("gone")][:top]
    sing = {t: [f for f in lst if f not in head and not (not drop_gone and gone(f))][:singles]
            for t, lst in lists.items()}
    cands = list(head)
    for t in lists:
        cands += [f for f in sing[t] if f not in cands]
    sets = {t: set(v[:top]) for t, v in lists.items()}
    names, overlap = list(sets), {}
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            u = sets[a] | sets[b]
            overlap[f"{a}|{b}"] = round(len(sets[a] & sets[b]) / len(u), 3) if u else 0.0
    return {"tools": out, "errors": errors, "times": times, "identifiers": words, "used": list(out),
            "fused": fused[:k], "top": top, "overlap": overlap, "moved": len(moved), "singles": sing,
            "candidates": cands, "notes": src.get("notes", []),
            "boyan": {"names": boyan.get("names") or [], "words": boyan.get("words") or [],
                      "used_words": q != q0} if boyan else None}
