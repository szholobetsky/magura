"""magura consensus: fusion, singles outside the fused top, any subset of sources."""
from magura import consensus as T

from test_image import MAP, _files


def test_fuse_ranks_agreement_first():
    fused = T._fuse({"a": ["x.py", "y.py"], "b": ["y.py", "z.py"]})
    assert fused[0]["file"] == "y.py" and fused[0]["tools"] == 2
    assert fused[0]["ranks"] == {"a": 2, "b": 1}


def test_glossary_alone_and_singles(tmp_path):
    _files(tmp_path)                                    # map.txt + glossary/ (test_image's demo)
    for rel in ("core/default_config.cfg", "rules/aliasing/AL06.py", "rules/aliasing/__init__.py"):
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x", encoding="utf-8")
    src = {"map": str(tmp_path / "map.txt"), "glossary": str(tmp_path / "glossary"), "notes": []}
    r = T.consensus("a rule on the min alias length", str(tmp_path), tools=["glossary"], top=1, singles=2,
                      sources=src)
    assert r["used"] == ["glossary"]
    assert len(r["candidates"]) == 3                    # the fused top 1 + 2 singles
    assert set(r["candidates"]) == {"core/default_config.cfg", "rules/aliasing/AL06.py", "rules/aliasing/__init__.py"}


def test_a_source_asked_for_but_missing_is_said(tmp_path):
    _files(tmp_path)
    src = {"map": str(tmp_path / "map.txt"), "glossary": str(tmp_path / "glossary"), "notes": []}
    (tmp_path / "core").mkdir()
    (tmp_path / "core" / "default_config.cfg").write_text("x", encoding="utf-8")
    r = T.consensus("min alias length", str(tmp_path), tools=["glossary", "gamayun"], sources=src)
    assert r["errors"]["gamayun"] == "not in this folder" and r["used"] == ["glossary"]


def test_files_gone_from_the_folder_are_left_out(tmp_path):
    _files(tmp_path)                                    # the map names files, none on disk
    src = {"map": str(tmp_path / "map.txt"), "glossary": str(tmp_path / "glossary"), "notes": []}
    r = T.consensus("min alias length", str(tmp_path), tools=["glossary"], sources=src)
    assert r["candidates"] == []


def test_no_dot_paths_in_the_fusion(tmp_path):
    """A source's .github/... file (history remembers it) never reaches the fused list."""
    from magura import consensus as T
    run = lambda *a: [{"file": ".github/workflows/ci.yml"}, {"file": "src/a.py"}]
    r = T.consensus("a task", str(tmp_path), sources={"remote": {"simargl": run}, "notes": []},
                      tools=["simargl"], root_given=False)
    assert [x["file"] for x in r["fused"]] == ["src/a.py"]
    assert T.hidden(".pre-commit-config.yaml") and not T.hidden("src/a.py")


def test_bm25_is_a_source_when_its_index_is_there(tmp_path):
    """svitovyd's word index: found in .svitovyd/<name>/, asked, left out when not ticked."""
    import pytest
    B = pytest.importorskip("svitovyd.bm25")
    (tmp_path / "a.py").write_text("# the customer pays twice\ndef pay():\n    pass\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("def other():\n    pass\n", encoding="utf-8")
    assert T.find_sources(tmp_path)["bm25"] is None
    B.build(str(tmp_path), str(tmp_path / ".svitovyd" / "bm25.db"), log=lambda s: None)      # beside an old map
    assert T.find_sources(tmp_path)["bm25"]
    (tmp_path / ".svitovyd" / "bm25.db").unlink()
    B.build(str(tmp_path), str(tmp_path / ".svitovyd" / "any" / "bm25.db"), log=lambda s: None)
    assert T.find_sources(tmp_path)["bm25"].endswith("bm25.db")
    r = T.consensus("customer", str(tmp_path))
    assert r["used"] == ["bm25"] and [x["file"] for x in r["fused"]] == ["a.py"]
    assert r["tools"]["bm25"][0]["why"] == "customer"


def test_why_simargl_names_a_file_is_its_nearest_past_tasks():
    u = lambda i, text, files, kind="task": {"unit_id": i, "unit_type": kind, "text_preview": text, "files": files}
    why = T.past_tasks([u("7", "Add a rule, a second <!--Thanks--> for", ["a\\x.py", "a/y.py"]), u("8", "word " * 40, ["a/x.py"]),
                        u("9", "third", ["a/x.py"]), u("0123456789abcdef", "fix\nbody", ["b.py"], "commit")])
    assert why["a/y.py"] == "7 Add a rule, a second" and why["b.py"] == "01234567 fix"
    assert why["a/x.py"].startswith("7 Add a rule, a second | 8 word") and why["a/x.py"].endswith("...") and "third" not in why["a/x.py"]
    assert T.past_tasks(None) == {}
