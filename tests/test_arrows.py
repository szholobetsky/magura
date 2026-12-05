"""Arrows between files: Java imports, the database by column and table, a MyBatis mapper and
its classes, and gamayun's history bridges."""
from magura.arrows import arrows_between, history_bridges
from magura.mentions import mentions

FILES = {
    "db/src/main/java/org/x/issue/IssueDto.java":
        "package org.x.issue;\npublic class IssueDto {\n  private String severity;\n"
        "  public String getSeverity() {\n    return severity;\n  }\n}\n",
    "ws/src/main/java/org/x/ws/SearchAction.java":
        "package org.x.ws;\nimport org.x.issue.IssueDto;\nclass SearchAction {\n"
        "  void f(IssueDto dto) {\n    if (dto.getSeverity() != null) {\n    }\n  }\n}\n",
    "ws/src/main/java/org/x/ws/Writer.java":
        "package org.x.ws;\nimport org.x.issue.IssueDto;\nclass Writer {\n"
        "  void f(IssueDto dto, String s) {\n    dto.setSeverity(s);\n  }\n}\n",
    "db/src/main/resources/org/x/issue/IssueMapper.xml":
        '<select id="x" resultType="org.x.issue.IssueDto">\n  select i.severity as severity\n'
        "  from issues i\n</select>\n"
        '<insert id="y" parameterType="org.x.issue.IssueDto">\n  insert into issues (severity) values (#{severity})\n'
        "</insert>\n",
    "db/src/schema/schema.ddl": 'CREATE TABLE "ISSUES"(\n  "SEVERITY" CHARACTER VARYING(10)\n);\n'
                                'CREATE TABLE "RULES"(\n  "NAME" VARCHAR(10)\n);\n',
    "db-migration/src/main/java/org/x/CreateOtherTable.java":
        'class CreateOtherTable {\n  void f() { b.setColumnName("severity"); }\n}\n',
}


def _project(tmp_path):
    for rel, text in FILES.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return str(tmp_path)


def _arrows(tmp_path):
    root = _project(tmp_path)
    return {(a["from"].rsplit("/", 1)[-1], a["to"].rsplit("/", 1)[-1], a["how"]) for a in
            arrows_between(root, mentions(root, "severity"))}


def test_java_reads_and_writes_through_the_import(tmp_path):
    got = _arrows(tmp_path)
    assert ("IssueDto.java", "SearchAction.java", "reads") in got
    assert ("Writer.java", "IssueDto.java", "writes") in got


def test_the_database_by_column_and_its_table(tmp_path):
    got = _arrows(tmp_path)
    assert ("schema.ddl", "IssueMapper.xml", "reads the column") in got
    assert ("IssueMapper.xml", "schema.ddl", "writes the column") in got
    # a severity column of another table: no arrow to a mapper that never names it
    assert not any(a == "CreateOtherTable.java" for a, _, _ in got)


def test_a_mapper_and_its_classes(tmp_path):
    got = _arrows(tmp_path)
    assert ("IssueMapper.xml", "IssueDto.java", "maps the result into") in got
    assert ("IssueDto.java", "IssueMapper.xml", "maps into the query") in got


def test_history_bridges(tmp_path):
    g = tmp_path / "g"
    g.mkdir()
    (g / "triples.txt").write_text(
        "file:a/IssueDto.java :: co_changes_with :: file:a/IssueMapper.xml  [src: n=7;g2=64.7;lift=161.79]\n"
        "file:a/IssueDto.java :: co_changes_with :: file:b/Other.java  [src: n=9;g2=80.0;lift=10.0]\n"
        "file:a/X.java :: co_changes_with :: file:a/Y.java  [src: n=1;g2=9.0;lift=2.0]\n", encoding="utf-8")
    got = history_bridges(["a/IssueDto.java", "a/IssueMapper.xml", "a/X.java", "a/Y.java"], str(g))
    assert [(b["a"], b["b"], b["n"]) for b in got] == [("a/IssueDto.java", "a/IssueMapper.xml", 7)]


def test_a_map_read_with_needles_keeps_only_the_lines_naming_them(tmp_path):
    from magura.codemap import CodeMap
    from magura.arrows import map_arrows
    p = tmp_path / "map_d3.txt"
    p.write_text("a/Reader.java\n  defines : Reader(ln:1)\n"
                 "  links  → a/Dto.java (call:getSeverities, call:getName)\n"
                 "  links  → a/Other.java (call:getName)\n"
                 "a/Dto.java\n  defines : getSeverities(ln:3), getName(ln:4)\n", encoding="utf-8")
    full, cut = CodeMap.load(str(p)), CodeMap.load(str(p), ["severit"])
    assert cut.files == full.files                       # file headers are always read
    # a line is read whole (getName beside getSeverities); a line without the needle is skipped
    assert {t for _, t, _ in cut.links["getName"]} == {"a/Dto.java"}
    assert {t for _, t, _ in full.links["getName"]} == {"a/Dto.java", "a/Other.java"}
    assert map_arrows(cut, "severities") == map_arrows(full, "severities")


def test_progress_only_when_asked(capsys, monkeypatch):
    """Steps with their seconds on stderr — never into an agent's pipe (not a terminal, no env)."""
    from magura import progress
    monkeypatch.delenv("MAGURA_PROGRESS", raising=False)
    progress.start(2, "magura")
    progress.step("one")
    progress.done()
    assert capsys.readouterr().err == ""                 # pytest's stderr is not a terminal
    progress.start(2, "magura", flag=True)
    progress.step("one")
    progress.step("two")
    progress.done()
    err = capsys.readouterr().err
    assert "magura [1/2] one ..." in err and "magura [2/2] two ..." in err and " s in all" in err


def test_console_texts_are_ascii():
    """What the tool prints to a console holds no exotic symbol (a Windows code page cannot show it):
    every string outside a docstring, except netguard / transfer (the web UI's own translations)."""
    import glob, io, os, tokenize
    import magura
    bad = []
    for f in glob.glob(os.path.join(os.path.dirname(magura.__file__), "**", "*.py"), recursive=True):
        if f.endswith(("netguard.py", "transfer.py")):
            continue
        src, prev = open(f, encoding="utf-8").read(), None
        for tk in tokenize.generate_tokens(io.StringIO(src).readline):
            if tk.type == tokenize.STRING or tk.type == getattr(tokenize, "FSTRING_MIDDLE", -1):
                doc = (tk.type == tokenize.STRING and tk.string.lstrip("rbuRBU").startswith(('"""', "'''"))
                       and prev in (tokenize.INDENT, tokenize.NEWLINE, tokenize.DEDENT, None))
                if not doc and any(ord(c) > 127 for c in tk.string):
                    bad.append(f"{os.path.basename(f)}:{tk.start[0]}")
            if tk.type not in (tokenize.COMMENT, tokenize.NL):
                prev = tk.type
    assert not bad, bad
