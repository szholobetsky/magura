"""Remote projects: Consensus over the pantheon's web UIs on other devices, no download.

A remote project is a name and, for each source, the address of the tool's web UI that has it:

  simargl   simargl ui   (port 8099)  name = "<store name>" or "<store name>/<index>"
  gamayun   gamayun ui   (port 8095)  name = the gamayun project
  svitovyd  svitovyd ui  (port 8097)  name = the map's project name (as its Maps page lists it)
  glossary  alkonost     (port 8090)  name = "<project>" or "<project>/<glossary>"
  boyan     boyan ui     (port 8094)  name = the boyan index (its vocabulary; its words go into the query)

Kept as plain text in ~/.magura/remote.json — {project: {source: {host, port, user, password,
name}}} — the same way every tool keeps its own password (netguard.py). The page writes them
and never reads them back: the API answers only which sources are saved and whether they
answer. Saving a source again replaces it.

Each remote source returns what the local one does ({file, score, why}), so consensus() fuses
them the same way. simargl, gamayun and svitovyd search where they are; the glossary is matched
against the code map here (alkonost has no term -> code search), so a remote glossary is
downloaded (its zip, with the svitovyd map) into ~/.magura/remote_cache/<project>/ and
refreshed after CACHE_TTL. The companions mark (gamayun's share of past tasks) and the moved /
gone paths need the indexes themselves: without the map here they are left out.
"""
from __future__ import annotations

import base64
import io
import json
import os
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

SOURCES = ("simargl", "gamayun", "svitovyd", "glossary", "boyan")
DEFAULT_PORTS = {"simargl": 8099, "gamayun": 8095, "svitovyd": 8097, "glossary": 8090, "boyan": 8094}
TIMEOUT = {"simargl": 300, "gamayun": 120, "svitovyd": 120, "glossary": 120, "boyan": 300}   # simargl embeds on CPU
CACHE_TTL = 600          # s: a downloaded glossary / map is fetched again after this
PREFIX = "remote:"       # a remote project in the place of a root folder


class RemoteError(ValueError):
    """An error worded without the saved values (no host, no login) — shown on the page."""


# ── the file ─────────────────────────────────────────────────────────────────

def _path(home):
    return Path(home) / "remote.json"


def load(home):
    try:
        data = json.loads(_path(home).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(home, data):
    p = _path(home)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def _project_name(name):
    name = (name or "").strip()
    if not name or len(name) > 80 or any(c in name for c in "/\\:") or name.startswith("."):
        raise RemoteError("a project name: letters, digits, spaces, . _ - (no / \\ :)")
    return name


def listing(home):
    """[{"name", "sources": {source: True}}] — which sources are saved, never their values."""
    return [{"name": n, "sources": {s: True for s in SOURCES if isinstance(v, dict) and s in v}}
            for n, v in sorted(load(home).items())]


def save(home, project, source, host, port, user, password, name):
    project = _project_name(project)
    if source not in SOURCES:
        raise RemoteError(f"unknown source: {source}")
    host = (host or "").strip()
    if not host or any(c in host for c in "/@?# "):
        raise RemoteError("an address: an IP or a host name, without http:// and without a port")
    try:
        port = int(port or DEFAULT_PORTS[source])
    except (TypeError, ValueError):
        raise RemoteError("a port is a number")
    if not 0 < port < 65536:
        raise RemoteError("a port is 1-65535")
    name = (name or "").strip()
    if not name:
        raise RemoteError("the name of the project there is needed")
    if user and ":" in user:
        raise RemoteError("a login without ':'")
    data = load(home)
    data.setdefault(project, {})[source] = {"host": host, "port": port, "user": user or "",
                                            "password": password or "", "name": name}
    _write(home, data)
    clear_cache(home, project)


def delete(home, project, source=None):
    data = load(home)
    if project not in data:
        raise RemoteError("no such remote project")
    if source:
        data[project].pop(source, None)
        if not data[project]:
            data.pop(project)
    else:
        data.pop(project)
    _write(home, data)
    clear_cache(home, project)


def entry(home, project, source):
    return (load(home).get(project) or {}).get(source)


# ── HTTP ─────────────────────────────────────────────────────────────────────

def _call(e, source, path, body=None, raw=False):
    url = f"http://{e['host']}:{e['port']}{path}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if body is not None else "GET")
    if body is not None:
        req.add_header("Content-Type", "application/json")
    if e.get("user") or e.get("password"):
        tok = base64.b64encode(f"{e.get('user', '')}:{e.get('password', '')}".encode()).decode()
        req.add_header("Authorization", "Basic " + tok)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT[source]) as r:
            payload = r.read()
    except urllib.error.HTTPError as err:
        if err.code == 401:
            raise RemoteError(f"{source}: the login or the password is wrong (401)")
        try:
            msg = json.loads(err.read()).get("error") or ""
        except Exception:
            msg = ""
        raise RemoteError(f"{source}: the service answered {err.code}" + (f" - {msg}" if msg else ""))
    except (urllib.error.URLError, OSError) as err:
        reason = getattr(err, "reason", err)
        kind = "timed out" if "timed out" in str(reason) else "unreachable (not started, another port, or not open to the network)"
        raise RemoteError(f"{source}: {kind}")
    if raw:
        return payload
    try:
        return json.loads(payload)
    except ValueError:
        raise RemoteError(f"{source}: the answer is not JSON - is it this tool on that port?")


def _pick(names, want, what, source):
    if want in names:
        return want
    raise RemoteError(f"{source}: no {what} '{want}' there" + (f" (there: {', '.join(sorted(names)[:12])})" if names else ""))


# ── resolving the name there ─────────────────────────────────────────────────

def _simargl_target(e):
    store_name, _, index = e["name"].partition("/")
    stores = _call(e, "simargl", "/api/stores").get("stores") or []
    by_name = {s["name"]: s for s in stores}
    s = by_name.get(_pick(list(by_name), store_name, "store", "simargl"))
    ix = [i for i in s.get("indexes") or []]
    if index:
        _pick([i["project"] for i in ix], index, "index", "simargl")
        return s["store"], index
    units = [i["project"] for i in ix if i.get("units")]
    if not units:
        raise RemoteError("simargl: the store has no index of past tasks - name one: <store>/<index>")
    return s["store"], ("default" if "default" in units else units[0])


def _svitovyd_map(e):
    maps = _call(e, "svitovyd", "/api/maps").get("maps") or []
    by_name = {}
    for m in maps:
        by_name.setdefault(m["name"], m["map"])
    return by_name[_pick(list(by_name), e["name"], "map", "svitovyd")]


def _alkonost_glossary(e):
    pname, _, gname = e["name"].partition("/")
    projects = _call(e, "glossary", "/api/projects")            # alkonost: a plain list [{id, name, root}]
    if isinstance(projects, dict):
        projects = projects.get("projects") or []
    by_name = {p.get("name"): p.get("id") for p in projects}
    pid = by_name[_pick(list(by_name), pname, "project", "glossary")]
    gl = [g["name"] for g in _call(e, "glossary", "/api/glossary/list?project=" + urllib.parse.quote(pid)).get("glossaries") or []]
    if gname:
        return pid, _pick(gl, gname, "glossary", "glossary")
    if not gl:
        raise RemoteError("glossary: the project has no glossary")
    return pid, gl[0]


# ── the searches (each returns what consensus's local one does) ────────────

def search_simargl(e, q, k, mode="task", sort="freq", top_k=10):
    from .consensus import past_tasks
    store, index = _simargl_target(e)
    r = _call(e, "simargl", "/api/search", {"store": store, "project": index, "query": q, "mode": mode or "task",
                                           "sort": sort or "freq", "top_n": min(k, 200), "top_k": top_k})
    why = past_tasks(r.get("units"))
    return [{"file": str(f["path"]).replace("\\", "/"), "score": round(float(f.get("score") or 0), 4),
             "why": why.get(str(f["path"]).replace("\\", "/"), "")} for f in r.get("files") or [] if f.get("path") and f["path"] != "unknown"]


def search_gamayun(e, q, k):
    r = _call(e, "gamayun", "/api/search", {"project": e["name"], "text": q, "k": min(k, 50)})
    return [{"file": str(f["target"]).replace("\\", "/"), "score": f.get("score"),
             "why": ", ".join(x["term"] for x in f.get("evidence", [])[:4])} for f in r.get("files") or []]


def search_svitovyd(e, q, k, words):
    r = _call(e, "svitovyd", "/api/search", {"map": _svitovyd_map(e), "text": q, "top": min(k, 200)})
    words.extend(r.get("words") or [])
    return [{"file": x["file"], "score": x.get("score"), "why": ", ".join(x.get("names") or [])} for x in r.get("files") or []]


def search_boyan(e, q, k):
    """{"files", "names", "words"} — boyan answers first; its words go into the others' query."""
    from .consensus import BOYAN_WORDS, BOYAN_WORDS_MODE
    r = _call(e, "boyan", "/api/search", {"project": e["name"], "text": q, "k": min(k, 200),
                                           "words_mode": BOYAN_WORDS_MODE, "top_words": BOYAN_WORDS})
    r["files"] = [{"file": str(f["file"]).replace("\\", "/"), "score": f.get("score"), "why": f.get("why", "")}
                  for f in r.get("files") or []]
    return r


# ── the downloaded parts: the glossary and the map ───────────────────────────

def _cache(home, project):
    return Path(home) / "remote_cache" / "".join(c if c.isalnum() or c in "._-" else "_" for c in project)


def clear_cache(home, project):
    shutil.rmtree(_cache(home, project), ignore_errors=True)


def _fresh(p):
    return p.exists() and time.time() - p.stat().st_mtime < CACHE_TTL


def cached_map(home, project):
    """The svitovyd map of a remote project, downloaded (for the glossary and moved paths)."""
    e = entry(home, project, "svitovyd")
    if not e:
        return None
    dest = _cache(home, project) / "map.txt"
    if not _fresh(dest):
        data = _call(e, "svitovyd", "/api/download?map=" + urllib.parse.quote(_svitovyd_map(e)), raw=True)
        if not data.startswith(b"# svitovyd map"):
            raise RemoteError("svitovyd: the map did not come")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    return str(dest)


def cached_glossary(home, project):
    e = entry(home, project, "glossary")
    if not e:
        return None
    dest = _cache(home, project) / "glossary"
    stamp = dest / ".fetched"
    if not _fresh(stamp):
        pid, g = _alkonost_glossary(e)
        data = _call(e, "glossary", f"/api/glossary/download?project={urllib.parse.quote(pid)}&name={urllib.parse.quote(g)}",
                     raw=True)
        shutil.rmtree(dest, ignore_errors=True)
        dest.mkdir(parents=True)
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            for info in zf.infolist():
                parts = info.filename.replace("\\", "/").split("/")[1:]       # the zip's top folder is the glossary's name
                if info.is_dir() or not parts or any(p in ("", ".", "..") for p in parts) or ":" in info.filename:
                    continue
                if parts[0] == ".simargl":                                   # its vector index is not used here
                    continue
                out = dest.joinpath(*parts)
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(zf.read(info))
        stamp.write_text(str(time.time()))
    return str(dest)


# ── what consensus() needs ─────────────────────────────────────────────────

def sources(home, project):
    """A sources dict for consensus(): "remote" holds a search function per saved source."""
    saved = load(home).get(project)
    if not saved:
        raise RemoteError(f"no remote project '{project}'")
    run = {}
    if "simargl" in saved:
        run["simargl"] = lambda q, k, mode, sort, top_k, words: search_simargl(saved["simargl"], q, k, mode, sort, top_k)
    if "gamayun" in saved:
        run["gamayun"] = lambda q, k, mode, sort, top_k, words: search_gamayun(saved["gamayun"], q, k)
    if "svitovyd" in saved:
        run["svitovyd"] = lambda q, k, mode, sort, top_k, words: search_svitovyd(saved["svitovyd"], q, k, words)
    src = {"store": None, "project": None, "gamayun": None, "map": None, "glossary": None, "boyan": None,
           "notes": [], "remote": run, "remote_name": project}
    if "boyan" in saved:
        src["remote_boyan"] = lambda q, k: search_boyan(saved["boyan"], q, k)
    if "glossary" in saved:
        def glossary_paths():
            mp = cached_map(home, project)
            if not mp:
                raise RemoteError("glossary: a remote glossary needs the svitovyd source too (its map)")
            return cached_glossary(home, project), mp
        src["remote_glossary"] = glossary_paths
    return src


def check(home, project):
    """{source: "ok" | an error} — does each saved source answer, with the name found there."""
    out = {}
    for s, e in (load(home).get(project) or {}).items():
        try:
            if s == "simargl":
                _simargl_target(e)
            elif s == "gamayun":
                names = [p["project"] for p in _call(e, "gamayun", "/api/projects").get("projects") or []]
                _pick(names, e["name"], "project", "gamayun")
            elif s == "svitovyd":
                _svitovyd_map(e)
            elif s == "glossary":
                _alkonost_glossary(e)
            elif s == "boyan":
                names = [p["project"] for p in _call(e, "boyan", "/api/projects").get("projects") or []]
                _pick(names, e["name"], "index", "boyan")
            out[s] = "ok"
        except RemoteError as err:
            out[s] = str(err)
        except Exception as err:                       # never the address in the message
            out[s] = f"{s}: {type(err).__name__}"
    return out
