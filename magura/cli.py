"""magura image <term> | magura search "<task>" | magura consensus "<task>" — the image of a term,
and the fusion of every source (simargl, gamayun, svitovyd, bm25, glossary, boyan) on one task.

The glossary folder: --glossary, else the only folder in ./.1bcoder/glossary/.
The map: --map, else ./.svitovyd/<name>/map.txt (codemap.find_map).
"""
import argparse
import json
import os
import sys

from . import glossary as gl
from .codemap import CodeMap
from .image import image, search


def _map(path):
    from .codemap import find_map
    path = path or find_map(".") or os.path.join(".svitovyd", "<name>", "map.txt")
    if not os.path.isfile(path):
        sys.exit(f"magura: no svitovyd map at {path} (svitovyd index, or --map)")
    return CodeMap.load(path)


def _glossary_dir():
    root = os.path.join(".1bcoder", "glossary")
    found = [os.path.join(root, d) for d in sorted(os.listdir(root))] if os.path.isdir(root) else []
    found = [d for d in found if os.path.isdir(d)]
    return found[0] if len(found) == 1 else None


def _glossary(path):
    if not path:
        path = _glossary_dir()
        if not path:
            sys.exit("magura: give the glossary folder (--glossary .1bcoder/glossary/<project>)")
    return gl.load(path)


def _consensus(a):
    """The fusion from the console — `magura consensus`."""
    from .consensus import SOURCES, find_sources, consensus
    query = sys.stdin.read().strip() if a.task == "-" else a.task
    if not query:
        sys.exit("magura: empty task")
    root = os.path.abspath(a.root)
    src = find_sources(root, a.store_dir)
    if a.project:                                  # simargl's index by name
        src["project"] = a.project
        if not src["store"]:
            st = a.store_dir if os.path.isabs(a.store_dir) else os.path.join(root, a.store_dir)
            src["store"] = st if os.path.isdir(st) else None
    for key, val in (("gamayun", a.gamayun), ("map", a.map), ("glossary", a.glossary)):
        if val:
            src[key] = val
    tools = [t.strip() for t in a.tools.split(",") if t.strip()] if a.tools else None
    try:
        r = consensus(query, root, tools=tools, k=max(50, a.top_n), top=a.top_n, singles=a.singles, sources=src,
                        expand=a.expand, drop_gone=False, words=not a.no_words)
        from . import progress
        progress.done()                            # the steps end before the answer is printed
    except ValueError as e:
        sys.exit(f"magura: {e}")
    # only files on disk here in text / paths: a path the history remembers but the folder no longer has
    # would send an agent to "file not found" (json keeps them, marked gone)
    gone = [x for x in r["fused"][:a.top_n] if x.get("gone")]
    fused = [x for x in r["fused"] if not x.get("gone")][:a.top_n]
    if a.format == "json":
        print(json.dumps({**r, "fused": r["fused"][:a.top_n]}, indent=1, ensure_ascii=False))
        return
    if a.format == "paths":                        # the fused top, then each source's singles: the set to look at
        shown = [x["file"] for x in fused]
        print("\n".join(shown + [f for fs in r["singles"].values() for f in fs if f not in shown]))
        return
    used = r["used"]
    n = len(used)
    if r.get("boyan"):
        b = r["boyan"]
        print("The project's names (boyan): " + (", ".join(x["name"] for x in b["names"]) or "none"))
        if b["words"]:
            print(("The project's words, added to the query: " if b.get("used_words") else
                   "The project's words (not added): ") + " ".join(b["words"]))
    print(f"Files for the task - {' + '.join(used)} ({n} of {len(SOURCES)} sources, fused):")
    why = {t: {x.get("now", x["file"]): x.get("why", "") for x in v} for t, v in r["tools"].items()}
    for i, x in enumerate(fused, 1):
        how = ", ".join(f"{t} #{rk}" for t, rk in x["ranks"].items())
        print(f"{i:3}. {x['file']}   [{x['tools']}/{n}: {how}]")
        near = why.get("simargl", {}).get(x["file"])      # the past tasks that changed it; titles hold commas
        lines = [f"simargl: {near}"] if near else []
        lines += [f"{t}: {', '.join(dict.fromkeys(w.strip() for w in why[t][x['file']].split(',')))}"
                 for t in ("svitovyd", "bm25", "gamayun", "glossary", "boyan") if why.get(t, {}).get(x["file"])]
        if x.get("share"):
            lines.append(f"companion: changes with {x['share'] * 100:.1f}% of all tasks")
        if x.get("was"):
            lines.append("was " + ", ".join(x["was"]))
        for ln in lines:
            print(f"       {ln[:150 if ln.startswith('simargl: ') else 110]}")
    shown = {x["file"] for x in fused}
    lone = [(t, f) for t, fs in r["singles"].items() for f in fs if f not in shown]
    if lone:
        print("Found by one source only, outside the fused top:")
        for t, f in lone:
            print(f"       {f}   [{t}]")
    if gone:
        print(f"({len(gone)} more file(s) from the task history are no longer in this folder - not shown)")
    words = [w["word"] if isinstance(w, dict) else str(w) for w in r["identifiers"]]
    if words:
        print(f"Words of the task the code knows: {', '.join(words[:12])}")
    for name, err in r["errors"].items():
        print(f"note: {name}: {err}")
    for note in r["notes"]:
        print(f"note: {note}")
    missing = [t for t in SOURCES if t not in used and t not in r["errors"]]
    if missing and not tools:
        print(f"note: not used - {', '.join(missing)} (no index in this folder)")


def main(argv=None):
    for s in (sys.stdout, sys.stderr):      # a Windows console (cp1251) must not stop the output; a pipe
        try:                                 # (an agent, 1bcoder) gets UTF-8, not the console's code page
            s.reconfigure(errors="replace") if s.isatty() else s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(prog="magura", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    pi = sub.add_parser("image", help="the code names that carry a term, and their files")
    pi.add_argument("term")
    pi.add_argument("--map")
    pi.add_argument("--glossary", help="adds the term's synonyms when it has an article")
    pi.add_argument("--top", type=int, default=15)
    pi.add_argument("--format", choices=["text", "json"], default="text")
    ps = sub.add_parser("search", help="task text -> glossary terms -> their images -> files")
    ps.add_argument("task")
    ps.add_argument("--map")
    ps.add_argument("--glossary")
    ps.add_argument("--top", type=int, default=20)
    ps.add_argument("--format", choices=["text", "json", "paths"], default="text")
    ps.add_argument("--expand", type=int, default=0, metavar="N",
                    help="add the N glossary terms nearest to the task by meaning (needs the glossary's simargl index)")
    pt = sub.add_parser("consensus", help="any of simargl, gamayun, svitovyd, bm25, glossary, boyan on one task, fused")
    pt.add_argument("task", help="the task text (title + description), or '-' to read it from stdin")
    pt.add_argument("--root", default=".", help="the project folder the sources are looked for in (default: .)")
    pt.add_argument("--store-dir", default=".simargl", help="simargl's store (default: <root>/.simargl)")
    pt.add_argument("--project", default=None, help="simargl's index (default: 'default', else the first with tasks)")
    pt.add_argument("--gamayun", default=None, metavar="DIR", help="gamayun project folder (default: under <root>/.gamayun)")
    pt.add_argument("--map", default=None, metavar="FILE", help="svitovyd map (default: <root>/.svitovyd/<name>/map.txt)")
    pt.add_argument("--no-words", action="store_true", help="do not add boyan's words to the others' query")
    pt.add_argument("--tools", help="a comma list of simargl,gamayun,svitovyd,bm25,glossary,boyan (default: all the folder has)")
    pt.add_argument("--top-n", type=int, default=10, help="the fused top")
    pt.add_argument("--singles", type=int, default=3, help="each source's own best files outside the fused top")
    pt.add_argument("--glossary", help="the glossary folder (default: the first in .1bcoder/glossary/)")
    pt.add_argument("--format", choices=["text", "json", "paths"], default="text")
    pt.add_argument("--progress", dest="progress", action="store_const", const=True, default=None,
                    help="the steps and their seconds on stderr (default: only at a terminal; MAGURA_PROGRESS=1)")
    pt.add_argument("--quiet", dest="progress", action="store_const", const=False, help="no steps")
    pt.add_argument("--expand", type=int, default=0, metavar="N",
                    help="add the N glossary terms nearest to the task by meaning (needs the glossary's simargl index)")
    for name, hlp in (("trace", "the way of one field through the layers: mentions by layer and kind, arrows"),
                      ("dead", "is the field used, or only defined and carried (a candidate for a person)")):
        pd = sub.add_parser(name, help=hlp)
        pd.add_argument("field")
        pd.add_argument("--root", default=".")
        pd.add_argument("--scope", help="only files whose path holds this text (e.g. issue)")
        pd.add_argument("--tests", action="store_true", help="count the test layer too")
        pd.add_argument("--lines", type=int, default=4, help="lines shown per layer")
        pd.add_argument("--format", choices=["text", "json"], default="text")
    pu = sub.add_parser("ui", help="the web UI (Flask): consensus, trace, image, search")
    pu.add_argument("--root", default=".", help="the project folder to open first")
    pu.add_argument("--bind", dest="bind", default=None, metavar="ADDR",
                    help="where to listen: 127.0.0.1 = this computer only (default), 0.0.0.0 = the network; else \"bind\" in ~/.magura/config.json")
    pu.add_argument("--port", type=int, default=8092)
    a = ap.parse_args(argv)
    if a.cmd == "ui":
        from .server import serve
        return serve(a.root, a.bind, a.port)
    if a.cmd == "consensus":
        from . import progress
        progress.start(None, "magura", a.progress)
        try:
            return _consensus(a)
        finally:
            progress.done()
    if a.cmd in ("trace", "dead"):
        from .trace import format_text, trace, verdict
        t = trace(a.root, a.field, a.tests, a.scope, between=a.cmd == "trace")
        if a.format == "json":
            print(json.dumps({"field": a.field, "verdict": verdict(t), "files": t["files"],
                              "table": {f"{L}/{k}": n for (L, k), n in t["table"].items()},
                              "arrows": [{"from": x, "to": y, "count": n, "at": t["arrow_where"][(x, y)][:5]}
                                         for (x, y), n in t["arrows"].most_common()],
                              "file_arrows": t["file_arrows"], "bridges": t["bridges"], "layer_of": t["layer_of"],
                              "mentions": t["mentions"] if a.cmd == "trace" else []}, indent=1, ensure_ascii=False))
        else:
            print(verdict(t) if a.cmd == "dead" else format_text(t, a.lines))
        return
    cm = _map(a.map)

    if a.cmd == "image":
        syn = []
        if a.glossary:
            syn = next((t.synonyms for t in gl.load(a.glossary) if t.name == a.term), [])
        ms = image(a.term, cm, syn)[:a.top]
        if a.format == "json":
            print(json.dumps([m.to_dict() for m in ms], indent=1, ensure_ascii=False))
            return
        if not ms:
            print(f"no code name carries '{a.term}'")
        for m in ms:
            print(f"{m.name}   (covers {m.score:.2f}{'' if m.via == a.term else ', as ' + m.via})")
            for f in m.definers[:3]:
                print(f"    defined in {f}")
            for f in m.users[:5]:
                print(f"    used in    {f}")
        return

    from .image import expand_terms
    gterms = _glossary(a.glossary)
    gdir = a.glossary or _glossary_dir()
    near = expand_terms(a.task, gdir, a.expand) if a.expand and gdir else []
    if near:
        print("Near by meaning: " + ", ".join(f"{t} ({s:.2f})" for t, s in near))
    terms, files = search(a.task, gterms, cm, a.top, expanded=near)
    if a.format == "json":
        print(json.dumps({"terms": [t.name for t in terms],
                          "files": [{"path": f, "score": round(s, 3),
                                     "why": [{"term": t, "name": n, "how": h} for _, t, n, h in why]}
                                    for f, s, why in files]}, indent=1, ensure_ascii=False))
        return
    if a.format == "paths":
        print("\n".join(f for f, _, _ in files))
        return
    print("Glossary terms in the task: " + (", ".join(t.name for t in terms) or "none"))
    for i, (f, s, why) in enumerate(files, 1):
        print(f"{i:3}. {f}   [{s:.2f}]")
        for _, t, n, h in why:
            print(f"       {t} -> {n} ({h})")


if __name__ == "__main__":
    main()
