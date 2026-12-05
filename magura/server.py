"""Magura web UI — Flask API + static pages (magura/webui, no build step), as the other tools
of the pantheon (svitovyd, gamayun, simargl): 8 themes, 6 languages, runs on a phone.

Start:  magura ui [--port 8092] [--root FOLDER] [--bind 127.0.0.1]

One project folder at a time: every request names its root (the folder with .svitovyd,
.simargl, .gamayun, .1bcoder/glossary, .boyan); folders once opened are remembered in
~/.magura/projects.json. Magura reads the tools' indexes and the code; it writes nothing there.

  GET  /api/projects                          the start folder + folders opened here + the pantheon's registries
  POST /api/sources   {root}                  what the folder has (simargl, gamayun, map, map_d3, glossary)
  POST /api/triangulate {root, task, tools, top, singles, expand}
  POST /api/image     {root, term}            the code names that carry a term, their files
  POST /api/search    {root, task, expand}    task -> glossary terms -> images -> files
  POST /api/trace     {root, field, scope, tests}   mentions by layer and kind, arrows, history bridges
  POST /api/snippet   {root, path, line}      the lines around one mention
  GET  /api/remote                            remote projects: which sources are saved (never their values)
  POST /api/remote/save  {project, source, host, port, user, password, name}   write (replace) one source
  POST /api/remote/delete {project, source?}  forget one source or the whole remote project
  POST /api/remote/check {project}            does each saved source answer
A remote project ("remote:<name>" in the place of root) works in Triangulate only (remote.py).
"""
from __future__ import annotations

import json
import os
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

from . import remote
from .netguard import Guard

UI_DIR = Path(__file__).parent / "webui"
HOME = Path(os.environ.get("MAGURA_HOME") or Path.home() / ".magura")
REGISTRY = HOME / "projects.json"

_start = "."
_traces = {}


def _remembered():
    try:
        return [p for p in json.loads(REGISTRY.read_text(encoding="utf-8")) if isinstance(p, str)]
    except (OSError, ValueError):
        return []


PANTHEON_HOME = Path.home()
TEMP = tempfile.gettempdir()          # scratch copies registered by tests and agents stay out


def _pantheon():
    """The project folders the other tools registered: simargl's stores (<folder>/.simargl),
    svitovyd's maps (<folder>/.svitovyd/<name>/map.txt), gamayun's projects (<root>/.gamayun/<name>;
    the old ones in ~/.gamayun have no folder), mokosh's projects (the folder itself)."""
    def read(*parts):
        try:
            return json.loads((PANTHEON_HOME.joinpath(*parts)).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
    out = []
    for s in read(".simargl", "stores.json") or []:
        if isinstance(s, str) and Path(s).name == ".simargl":
            out.append(str(Path(s).parent))
    for m in read(".svitovyd", "maps.json") or []:
        if isinstance(m, str) and Path(m).parent.name == ".svitovyd":                  # written before the rule
            out.append(str(Path(m).parent.parent))
        elif isinstance(m, str) and Path(m).parent.parent.name == ".svitovyd":         # .svitovyd/<name>/map.txt
            out.append(str(Path(m).parent.parent.parent))
    g = read(".gamayun", "projects.json")
    for v in (g.values() if isinstance(g, dict) else []):
        if isinstance(v, dict) and v.get("root") and Path(v.get("dir", "")).parent.name == ".gamayun" \
                and os.path.normcase(os.path.abspath(v["root"])) != os.path.normcase(str(PANTHEON_HOME)):
            out.append(v["root"])
    for p in read(".mokosh", "projects.json") or []:          # its datasets: <folder>/.mokosh/<name>
        if isinstance(p, str):
            out.append(str(Path(p).parent.parent) if Path(p).parent.name == ".mokosh" else p)
    return out


def _known():
    """Folders opened here first (the latest on top), then those of the pantheon's registries;
    each once, only the ones on disk, never a temporary folder."""
    tmp = os.path.normcase(os.path.abspath(TEMP))
    seen, out = set(), []
    for p in _remembered() + _pantheon():
        key = os.path.normcase(os.path.abspath(p))
        if key in seen or key.startswith(tmp) or not os.path.isdir(p):
            continue
        seen.add(key)
        out.append(os.path.abspath(p))
    return out


def _remember(root):
    p = os.path.abspath(root)
    known = [x for x in _remembered() if os.path.abspath(x) != p]
    HOME.mkdir(parents=True, exist_ok=True)
    REGISTRY.write_text(json.dumps([p] + known[:29], indent=1), encoding="utf-8")


def _root(data):
    root = (data.get("root") or _start).strip()
    if root.startswith(remote.PREFIX):
        raise ValueError("a remote project: only Triangulate works on it (the rest reads the code here)")
    if not os.path.isdir(root):
        raise ValueError(f"no such folder: {root}")
    return os.path.abspath(root)


def _inside(root, rel):
    full = os.path.abspath(os.path.join(root, rel))
    if os.path.commonpath([full, root]) != root:
        raise ValueError("a path outside the project")
    return full


def create_app():
    app = Flask(__name__, static_folder=None)
    Guard("magura", lambda: HOME).install(app)      # password + network warning

    @app.errorhandler(Exception)
    def _err(e):
        code = 400 if isinstance(e, (ValueError, KeyError, FileNotFoundError)) else 500
        return jsonify({"error": f"{type(e).__name__}: {e}"}), code

    @app.get("/")
    def index():
        return send_from_directory(UI_DIR, "index.html")

    @app.get("/ui/<path:p>")
    def ui(p):
        return send_from_directory(UI_DIR, p)

    @app.get("/api/projects")
    def projects():
        start = os.path.abspath(_start)
        # the start folder is listed once: it is usually remembered too
        same = lambda p: os.path.normcase(os.path.abspath(p)) == os.path.normcase(start)
        return jsonify({"start": start, "known": [p for p in _known() if not same(p)]})

    @app.post("/api/sources")
    def sources():
        from .triangulate import find_sources
        d = request.get_json(force=True) or {}
        if (d.get("root") or "").startswith(remote.PREFIX):
            name = d["root"][len(remote.PREFIX):]
            saved = next((p["sources"] for p in remote.listing(HOME) if p["name"] == name), None)
            if saved is None:
                raise ValueError(f"no remote project '{name}'")
            return jsonify({"remote": name, "store": bool(saved.get("simargl")), "gamayun": bool(saved.get("gamayun")),
                            "map": bool(saved.get("svitovyd")), "glossary": bool(saved.get("glossary")),
                            "boyan": bool(saved.get("boyan")),
                            "glossaries": [], "map_d3": False, "vectors": False, "notes": []})
        root = _root(d)
        src = find_sources(root)
        gl = os.path.join(root, ".1bcoder", "glossary")
        src["glossaries"] = sorted(d for d in os.listdir(gl) if os.path.isdir(os.path.join(gl, d))) \
            if os.path.isdir(gl) else []
        src["map_d3"] = bool(src.get("map")) and os.path.isfile(os.path.join(os.path.dirname(src["map"]), "map_d3.txt"))
        src["vectors"] = bool(src.get("glossary")) and os.path.isdir(os.path.join(src["glossary"], ".simargl", "glossary"))
        if any(src.get(k) for k in ("store", "gamayun", "map", "glossary", "boyan")):
            _remember(root)
        return jsonify(src)

    @app.post("/api/triangulate")
    def tri():
        from .triangulate import find_sources, triangulate
        d = request.get_json(force=True) or {}
        if (d.get("root") or "").startswith(remote.PREFIX):            # the tools on other devices
            root, root_given = ".", False
            src = remote.sources(HOME, d["root"][len(remote.PREFIX):])
        else:
            root, root_given = _root(d), True
            src = find_sources(root)
            if d.get("glossary"):
                src["glossary"] = os.path.join(root, ".1bcoder", "glossary", d["glossary"])
        r = triangulate(d.get("task", ""), root, tools=d.get("tools") or None, top=int(d.get("top") or 10),
                        singles=int(d.get("singles") or 3), sources=src, expand=int(d.get("expand") or 0),
                        root_given=root_given, words=d.get("words", True) is not False)
        r["fused"] = r["fused"][: max(r["top"], 20)]
        r["tools"] = {t: v[:20] for t, v in r["tools"].items()}
        return jsonify(r)

    # ── remote projects: written here, never read back (remote.py) ──────────
    @app.get("/api/remote")
    def remote_list():
        return jsonify({"projects": remote.listing(HOME), "sources": list(remote.SOURCES),
                        "ports": remote.DEFAULT_PORTS})

    @app.post("/api/remote/save")
    def remote_save():
        d = request.get_json(force=True) or {}
        remote.save(HOME, d.get("project"), d.get("source"), d.get("host"), d.get("port"),
                    d.get("user") or "", d.get("password") or "", d.get("name"))
        return jsonify({"ok": True, "projects": remote.listing(HOME)})

    @app.post("/api/remote/delete")
    def remote_delete():
        d = request.get_json(force=True) or {}
        remote.delete(HOME, d.get("project", ""), d.get("source") or None)
        return jsonify({"ok": True, "projects": remote.listing(HOME)})

    @app.post("/api/remote/check")
    def remote_check():
        d = request.get_json(force=True) or {}
        return jsonify({"check": remote.check(HOME, d.get("project", ""))})

    @app.post("/api/image")
    def img():
        from . import glossary as gl
        from .codemap import CodeMap
        from .image import image
        from .triangulate import find_sources
        d = request.get_json(force=True) or {}
        root = _root(d)
        src = find_sources(root)
        if not src.get("map"):
            raise ValueError("no svitovyd map in this folder (svitovyd index)")
        syn = []
        if src.get("glossary"):
            syn = next((t.synonyms for t in gl.load(src["glossary"]) if t.name == d.get("term")), [])
        ms = image((d.get("term") or "").strip(), CodeMap.load(src["map"]), syn)[:40]
        return jsonify({"term": d.get("term"), "names": [m.to_dict() for m in ms]})

    @app.post("/api/search")
    def srch():
        from . import glossary as gl
        from .codemap import CodeMap
        from .image import expand_terms, search
        from .triangulate import find_sources
        d = request.get_json(force=True) or {}
        root = _root(d)
        src = find_sources(root)
        if not (src.get("map") and src.get("glossary")):
            raise ValueError("needs a svitovyd map and a glossary (.1bcoder/glossary/<project>)")
        task = d.get("task", "")
        near = expand_terms(task, src["glossary"], int(d.get("expand") or 0)) if d.get("expand") else []
        terms, files = search(task, gl.load(src["glossary"]), CodeMap.load(src["map"]), 25, expanded=near)
        return jsonify({"terms": [t.name for t in terms], "near": near,
                        "files": [{"path": f, "score": round(s, 3),
                                   "why": [{"term": t, "name": n, "how": h} for _, t, n, h in why]}
                                  for f, s, why in files]})

    @app.post("/api/trace")
    def trc():
        from .layers import ORDER
        from .trace import KINDS, trace, verdict
        d = request.get_json(force=True) or {}
        root = _root(d)
        field = (d.get("field") or "").strip()
        if not field:
            raise ValueError("type a field: severity, weight, status ...")
        key = (root, field, d.get("scope") or "", bool(d.get("tests")))
        t = _traces.get(key) or trace(root, field, bool(d.get("tests")), d.get("scope") or None)
        _traces[key] = t
        if len(_traces) > 8:
            _traces.pop(next(iter(_traces)))
        files = defaultdict(lambda: {"kinds": Counter(), "lines": []})
        for m in t["mentions"]:
            f = files[m["file"]]
            f["layer"] = m["layer"]
            f["kinds"][m["kind"]] += 1
            f["lines"].append({"line": m["line"], "kind": m["kind"], "text": m["text"]})
        lanes = {L: [] for L in ORDER}
        for path, f in files.items():
            lanes[f["layer"]].append({"path": path, "kinds": dict(f["kinds"]), "n": sum(f["kinds"].values())})
        for L in lanes:
            lanes[L].sort(key=lambda x: -x["n"])
        return jsonify({
            "field": field, "verdict": verdict(t), "files": t["files"], "mentions": len(t["mentions"]),
            "order": ORDER, "kinds": KINDS,
            "table": {L: {k: t["table"][(L, k)] for k in KINDS} for L in ORDER},
            "lanes": lanes, "lines": {p: f["lines"] for p, f in files.items()},
            "file_arrows": sorted(t["file_arrows"], key=lambda a: -len(a["at"]))[:400],
            "bridges": t["bridges"][:200],
            "inline": [{"from": a, "to": b, "n": n, "at": t["arrow_where"][(a, b)][:3]}
                       for (a, b), n in t["arrows"].most_common(30)],
            "related": t["related"].most_common(20)})

    @app.post("/api/snippet")
    def snippet():
        d = request.get_json(force=True) or {}
        root = _root(d)
        full = _inside(root, d.get("path", ""))
        line = int(d.get("line") or 1)
        with open(full, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
        a, b = max(1, line - 6), min(len(lines), line + 6)
        return jsonify({"path": d.get("path"), "from": a, "line": line, "lines": lines[a - 1:b]})

    return app


def serve(root=".", host=None, port=8092):
    """host: --bind; None = "bind" in ~/.magura/config.json, else 127.0.0.1."""
    global _start
    host = Guard("magura", lambda: HOME).bind(host)
    _start = root
    from waitress import serve as waitress_serve
    print(f"magura ui: http://{host}:{port}/  (project folder: {os.path.abspath(root)})", flush=True)
    app = create_app()
    app.config["NETGUARD_BIND"] = host
    Guard("magura", lambda: HOME).startup_note(host, port)
    waitress_serve(app, host=host, port=port, threads=8)
