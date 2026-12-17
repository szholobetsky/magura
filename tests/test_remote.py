"""Remote projects: the tools' web UIs on other devices answer Consensus (remote.py).
Five fake services on real local ports, each behind Basic auth as netguard makes it."""
import base64
import io
import json
import threading
import zipfile

import pytest
from flask import Flask, Response, jsonify, request
from werkzeug.serving import make_server

from magura import remote, server

MAP = ("# svitovyd map — /there/proj  depth: 2\n\n"
       "src/rules/AL06.py\n  defines : Rule_AL06(ln:10), max_alias_length(ln:20)\n\n"
       "src/core/default_config.cfg\n  defines : max_alias_length(ln:5)\n")


def _guarded(app, user="u", pwd="p"):
    @app.before_request
    def _auth():
        h = request.headers.get("Authorization", "")
        if h != "Basic " + base64.b64encode(f"{user}:{pwd}".encode()).decode():
            return Response("Unauthorized", 401, {"WWW-Authenticate": 'Basic realm="x"'})
    return app


def fake_simargl():
    app = _guarded(Flask("simargl"))

    @app.get("/api/stores")
    def stores():
        return jsonify({"stores": [{"store": "/there/.simargl", "name": "sqlfluff",
                                    "indexes": [{"project": "default", "units": True, "files": False}]}]})

    @app.post("/api/search")
    def search():
        b = request.get_json()
        assert b["store"] == "/there/.simargl" and b["project"] == "default"
        return jsonify({"files": [{"path": "src\\rules\\AL06.py", "score": 0.9, "module": "rules"},
                                  {"path": "unknown", "score": 0.1}],
                        "units": [{"unit_id": "77", "unit_type": "task", "text_preview": "AL06: alias length, again",
                                   "files": ["src\\rules\\AL06.py"]}]})
    return app


def fake_gamayun():
    app = _guarded(Flask("gamayun"))

    @app.get("/api/projects")
    def projects():
        return jsonify({"projects": [{"project": "sqlfluff"}]})

    @app.post("/api/search")
    def search():
        assert request.get_json()["project"] == "sqlfluff"
        return jsonify({"files": [{"target": "src/core/default_config.cfg", "score": 2.0, "evidence": [{"term": "alias"}]},
                                  {"target": "src/rules/AL06.py", "score": 1.0, "evidence": []}]})
    return app


def fake_svitovyd():
    app = _guarded(Flask("svitovyd"))

    @app.get("/api/maps")
    def maps():
        return jsonify({"maps": [{"name": "sqlfluff", "map": "/there/.svitovyd/map.txt"}]})

    @app.post("/api/search")
    def search():
        assert request.get_json()["map"] == "/there/.svitovyd/map.txt"
        SEEN.append(request.get_json()["text"])
        return jsonify({"files": [{"file": "src/rules/AL06.py", "score": 3, "names": ["max_alias_length"]}],
                        "words": [{"word": "alias"}]})

    @app.get("/api/download")
    def download():
        return Response(MAP.encode("utf-8"))
    return app


def fake_alkonost():
    app = _guarded(Flask("alkonost"))

    @app.get("/api/projects")
    def projects():
        return jsonify([{"id": "abc", "name": "sqlfluff", "root": "/there"}])

    @app.get("/api/glossary/list")
    def glist():
        return jsonify({"glossaries": [{"name": "docs"}]})

    @app.get("/api/glossary/download")
    def gdown():
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("docs/glossary.md", "- alias length\n")
            zf.writestr("docs/alias length.md", "# alias length\nDEFINITION: the longest alias allowed\n")
            zf.writestr("docs/../../evil.txt", "x")                       # never written outside
        return Response(buf.getvalue(), mimetype="application/zip")
    return app


SEEN = []          # the queries svitovyd was asked


def fake_boyan():
    app = _guarded(Flask("boyan"))

    @app.get("/api/projects")
    def projects():
        return jsonify({"projects": [{"project": "sqlfluff"}]})

    @app.post("/api/search")
    def search():
        assert request.get_json()["project"] == "sqlfluff"
        return jsonify({"files": [{"file": "src\\rules\\AL06.py", "score": 1.5, "why": "alias"}],
                        "names": [{"name": "alias", "score": 1.5, "files": 3}], "words": ["max_alias_length", "rule"]})
    return app


@pytest.fixture(scope="module")
def services():
    out = {}
    for name, factory in (("simargl", fake_simargl), ("gamayun", fake_gamayun),
                          ("svitovyd", fake_svitovyd), ("glossary", fake_alkonost), ("boyan", fake_boyan)):
        srv = make_server("127.0.0.1", 0, factory())
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        out[name] = srv
    yield {k: v.server_port for k, v in out.items()}
    for s in out.values():
        s.shutdown()


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "HOME", tmp_path / "home")
    monkeypatch.setattr(server, "REGISTRY", tmp_path / "home" / "projects.json")
    monkeypatch.setattr(server, "PANTHEON_HOME", tmp_path / "user")
    return server.create_app().test_client(), tmp_path / "home"


def save_all(c, ports, pwd="p"):
    for s, port in ports.items():
        r = c.post("/api/remote/save", json={"project": "phone", "source": s, "host": "127.0.0.1", "port": port,
                                             "user": "u", "password": pwd, "name": "sqlfluff"})
        assert r.status_code == 200, r.get_json()


def test_values_are_written_never_shown(app, services):
    c, home = app
    save_all(c, services)
    listed = c.get("/api/remote").get_json()
    text = json.dumps(listed)
    assert listed["projects"] == [{"name": "phone", "sources": {s: True for s in remote.SOURCES}}]
    assert "127.0.0.1" not in text and '"p"' not in text and "sqlfluff" not in text
    saved = json.loads((home / "remote.json").read_text(encoding="utf-8"))
    assert saved["phone"]["simargl"] == {"host": "127.0.0.1", "port": services["simargl"], "user": "u",
                                         "password": "p", "name": "sqlfluff"}
    # saved again: replaced
    c.post("/api/remote/save", json={"project": "phone", "source": "simargl", "host": "10.0.0.9", "port": 1,
                                     "user": "", "password": "", "name": "other"})
    assert json.loads((home / "remote.json").read_text(encoding="utf-8"))["phone"]["simargl"]["host"] == "10.0.0.9"


def test_check_and_wrong_password_say_nothing_of_the_address(app, services):
    c, _ = app
    save_all(c, services)
    assert c.post("/api/remote/check", json={"project": "phone"}).get_json()["check"] == {s: "ok" for s in remote.SOURCES}
    save_all(c, services, pwd="wrong")
    chk = c.post("/api/remote/check", json={"project": "phone"}).get_json()["check"]
    assert all("401" in v and "127.0.0.1" not in v for v in chk.values())
    c.post("/api/remote/save", json={"project": "phone", "source": "gamayun", "host": "127.0.0.1",
                                     "port": services["gamayun"], "user": "u", "password": "p", "name": "nope"})
    assert "no project 'nope'" in c.post("/api/remote/check", json={"project": "phone"}).get_json()["check"]["gamayun"]


def test_consensus_over_remote_sources(app, services):
    c, home = app
    save_all(c, services)
    src = c.post("/api/sources", json={"root": "remote:phone"}).get_json()
    assert src["remote"] == "phone" and src["store"] and src["glossary"]
    r = c.post("/api/consensus", json={"root": "remote:phone", "task": "alias length too short"}).get_json()
    assert not r.get("errors"), r.get("errors")
    assert set(r["used"]) == set(remote.SOURCES)
    assert r["tools"]["glossary"], "the downloaded glossary matched nothing"
    assert r["fused"][0]["file"] == "src/rules/AL06.py" and r["fused"][0]["tools"] == 5
    assert r["tools"]["simargl"][0]["why"] == "77 AL06: alias length, again"     # the past task, not the module
    # boyan answered first: its words went into the query the others were asked
    assert r["boyan"]["names"][0]["name"] == "alias" and r["boyan"]["used_words"]
    assert SEEN[-1].endswith("max_alias_length rule")
    r = c.post("/api/consensus", json={"root": "remote:phone", "task": "alias length too short", "words": False}).get_json()
    assert SEEN[-1] == "alias length too short" and not r["boyan"]["used_words"]
    assert not (home / "remote_cache").parent.joinpath("..", "evil.txt").resolve().exists()
    # the other tabs read the code here: refused for a remote project
    assert "remote project" in c.post("/api/trace", json={"root": "remote:phone", "field": "x"}).get_json()["error"]


def test_a_missing_source_is_named_and_the_rest_answer(app, services):
    c, _ = app
    c.post("/api/remote/save", json={"project": "one", "source": "gamayun", "host": "127.0.0.1",
                                     "port": services["gamayun"], "user": "u", "password": "p", "name": "sqlfluff"})
    r = c.post("/api/consensus", json={"root": "remote:one", "task": "alias", "tools": ["gamayun", "simargl"]}).get_json()
    assert r["used"] == ["gamayun"] and "remote project" in r["errors"]["simargl"]


def test_forget_and_bad_input(app, services):
    c, _ = app
    save_all(c, services)
    c.post("/api/remote/delete", json={"project": "phone", "source": "simargl"})
    assert "simargl" not in c.get("/api/remote").get_json()["projects"][0]["sources"]
    c.post("/api/remote/delete", json={"project": "phone"})
    assert c.get("/api/remote").get_json()["projects"] == []
    bad = [{"project": "a/b"}, {"host": "http://x"}, {"port": "x"}, {"name": ""}, {"source": "radogast"}]
    for b in bad:
        body = {"project": "p", "source": "gamayun", "host": "h", "port": 1, "name": "n", **b}
        assert c.post("/api/remote/save", json=body).status_code == 400, b


def test_unreachable_is_worded_without_the_address(tmp_path):
    remote.save(tmp_path, "x", "gamayun", "127.0.0.1", 1, "", "", "p")
    msg = remote.check(tmp_path, "x")["gamayun"]
    assert "unreachable" in msg and "127.0.0.1" not in msg
