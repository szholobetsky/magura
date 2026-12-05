"""The web UI's API on a small project: sources, image, trace, triangulate (glossary only),
the snippet and its guard against paths outside the project; the page and every UI file load."""
import json
import os

import pytest

from magura import server
from test_arrows import FILES
from test_image import MAP


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("MAGURA_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(server, "HOME", tmp_path / "home")
    monkeypatch.setattr(server, "REGISTRY", tmp_path / "home" / "projects.json")
    monkeypatch.setattr(server, "PANTHEON_HOME", tmp_path / "user")
    monkeypatch.setattr(server, "TEMP", str(tmp_path / "temp"))     # tmp_path itself is in the temp folder
    root = tmp_path / "proj"
    for rel, text in FILES.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    (root / ".svitovyd").mkdir()
    (root / ".svitovyd" / "map.txt").write_text(MAP, encoding="utf-8")
    g = root / ".1bcoder" / "glossary" / "demo"
    g.mkdir(parents=True)
    (g / "min-alias-length.md").write_text("# min-alias-length\n\nSEEN:\n", encoding="utf-8")
    server._traces.clear()
    return str(root), server.create_app().test_client()


def post(c, url, body):
    r = c.post(url, data=json.dumps(body), content_type="application/json")
    return r.status_code, r.get_json()


def test_the_page_and_its_files_load(project):
    _, c = project
    assert c.get("/").status_code == 200
    for f in ("app.js", "i18n.js", "style.css", "lang/en.js", "lang/uk.js", "themes/dark.css"):
        assert c.get(f"/ui/{f}").status_code == 200, f


def test_sources_and_remembered(project):
    root, c = project
    code, s = post(c, "/api/sources", {"root": root})
    assert code == 200 and s["map"] and s["glossaries"] == ["demo"] and not s["map_d3"]
    assert c.get("/api/projects").get_json()["known"] == [os.path.abspath(root)]


def test_image_and_trace(project):
    root, c = project
    code, r = post(c, "/api/image", {"root": root, "term": "min-alias-length"})
    assert code == 200 and r["names"][0]["name"] == "min_alias_length"
    code, r = post(c, "/api/trace", {"root": root, "field": "severity"})
    assert code == 200 and r["mentions"] > 0
    assert any(c_["path"].endswith("IssueDto.java") for c_ in r["lanes"]["dto"])
    assert any(a["how"] == "reads the column" for a in r["file_arrows"])


def test_triangulate_with_the_glossary_alone(project):
    root, c = project
    code, r = post(c, "/api/triangulate", {"root": root, "task": "min alias length", "tools": ["glossary"]})
    assert code == 200 and r["used"] == ["glossary"]


def test_snippet_and_a_path_outside(project):
    root, c = project
    code, r = post(c, "/api/snippet", {"root": root, "path": "db/src/main/java/org/x/issue/IssueDto.java", "line": 3})
    assert code == 200 and "severity" in "\n".join(r["lines"])
    code, r = post(c, "/api/snippet", {"root": root, "path": "../outside.txt", "line": 1})
    assert code == 400 and "outside" in r["error"]


def test_projects_come_from_the_pantheon_registries(project, tmp_path):
    _, c = project
    user = tmp_path / "user"
    a, b, d, e = (tmp_path / n for n in ("a", "b", "d", "e"))
    for f in (a, b, d, e):
        f.mkdir()
    for tool, data in {".simargl/stores.json": [str(a / ".simargl")],
                       ".svitovyd/maps.json": [str(b / ".svitovyd" / "map.txt"), str(tmp_path / "x" / "map.txt")],
                       ".gamayun/projects.json": {"p": {"dir": str(d / ".gamayun" / "p"), "root": str(d)},
                                                  "old": {"dir": str(user / ".gamayun" / "old"), "root": str(user)}},
                       ".mokosh/projects.json": [str(e / ".mokosh" / "ds"), str(a), str(tmp_path / "gone")]}.items():
        p = user / tool
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data), encoding="utf-8")
    known = c.get("/api/projects").get_json()["known"]
    # a map outside .svitovyd, a gamayun project in ~/.gamayun and a folder not on disk name no project
    assert known == [str(a), str(b), str(d), str(e)]
