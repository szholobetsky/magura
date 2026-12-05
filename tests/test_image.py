"""The image of a term over a small svitovyd map and glossary."""
import os

from magura import glossary as gl
from magura.codemap import CodeMap, split_identifier
from magura.image import image, search, stem, task_terms

MAP = """\
# svitovyd map — demo  depth:2

core/default_config.cfg
  defines : min_alias_length(ln:435), max_alias_length(ln:436), quoted_identifiers_policy(ln:515)

rules/aliasing/AL06.py
  defines : Rule_AL06(ln:10), _eval(ln:52)
  links  → core/default_config.cfg (expr:max_alias_length, expr:min_alias_length)

rules/aliasing/__init__.py
  defines : get_rules(ln:20)
  links  → core/default_config.cfg (expr:max_alias_length, expr:min_alias_length)
  links  → rules/aliasing/AL06.py (import,expr:Rule_AL06)

parser/segments.py
  defines : IdentifierSegment(ln:75), CodeSegment(ln:11)

dialects/ansi.py
  links  → parser/segments.py (import:IdentifierSegment, call:CodeSegment)
"""


def _files(tmp_path):
    m = tmp_path / "map.txt"
    m.write_text(MAP, encoding="utf-8")
    g = tmp_path / "glossary"
    g.mkdir()
    (g / "min-alias-length.md").write_text("# min-alias-length\n\nDEFINITION:\n\nSEEN:\n- file: docs/rules.md:3\n",
                                          encoding="utf-8")
    (g / "identifier.md").write_text("# identifier\n\nDEFINITION:\nA name of a database object.\n\nSYNONYM:\n"
                                     "- naked identifier\n", encoding="utf-8")
    (g / "identifiers.md").write_text("# identifiers\n\nSEEN:\n", encoding="utf-8")
    (g / "glossary.md").write_text("identifier\nidentifiers\nmin-alias-length\n", encoding="utf-8")
    return CodeMap.load(str(m)), gl.load(str(g))


def test_split_and_stem():
    assert split_identifier("IdentifierSegment") == ["identifier", "segment"]
    assert split_identifier("min_alias_length") == ["min", "alias", "length"]
    assert [stem(w) for w in ("identifiers", "aliases", "policies", "class")] == ["identifier", "alias", "policy", "class"]


def test_the_map_gives_definers_and_users(tmp_path):
    cm, _ = _files(tmp_path)
    assert cm.definers["min_alias_length"] == {"core/default_config.cfg"}
    assert cm.users["min_alias_length"] == {"rules/aliasing/AL06.py", "rules/aliasing/__init__.py"}
    assert cm.users["IdentifierSegment"] == {"dialects/ansi.py"}


def test_image_of_a_term(tmp_path):
    cm, _ = _files(tmp_path)
    ms = {m.name: m for m in image("min-alias-length", cm)}
    assert set(ms) == {"min_alias_length"}
    m = ms["min_alias_length"]
    assert m.score == 1.0 and m.definers == ["core/default_config.cfg"]
    assert m.users == ["rules/aliasing/AL06.py", "rules/aliasing/__init__.py"]
    names = [m.name for m in image("identifier", cm)]
    assert "IdentifierSegment" in names and "quoted_identifiers_policy" in names


def test_the_glossary_is_read(tmp_path):
    _, terms = _files(tmp_path)
    by = {t.name: t for t in terms}
    assert set(by) == {"identifier", "identifiers", "min-alias-length"}
    assert by["identifier"].definition == "A name of a database object."
    assert by["identifier"].synonyms == ["naked identifier"]
    assert by["min-alias-length"].seen == ["docs/rules.md:3"]


def test_task_terms_fold_plurals_once(tmp_path):
    _, terms = _files(tmp_path)
    got = [t.name for t in task_terms("report identifiers longer than 8 characters", terms)]
    assert got == ["identifier"]


def test_an_expanded_term_reaches_files_the_words_did_not(tmp_path):
    """'longer than 8 characters' has no word of min-alias-length; a term near by meaning,
    given from outside (the glossary's simargl index), still reaches its image, at half weight."""
    cm, terms = _files(tmp_path)
    _, plain = search("report names longer than 8 characters", terms, cm)
    assert plain == []
    _, files = search("report names longer than 8 characters", terms, cm, expanded=[("min-alias-length", 0.7)])
    assert "rules/aliasing/AL06.py" in [f for f, _, _ in files]


def test_expand_without_an_index_is_nothing(tmp_path):
    from magura.image import expand_terms
    _files(tmp_path)
    assert expand_terms("anything", str(tmp_path / "glossary"), 5) == []


def test_search_reaches_the_files_through_the_image(tmp_path):
    cm, terms = _files(tmp_path)
    matched, files = search("a rule on the min alias length", terms, cm)
    assert [t.name for t in matched] == ["min-alias-length"]
    paths = [f for f, _, _ in files]
    assert set(paths) == {"core/default_config.cfg", "rules/aliasing/AL06.py", "rules/aliasing/__init__.py"}
    why = dict((f, w) for f, _, w in files)
    assert why["rules/aliasing/AL06.py"][0][1:] == ("min-alias-length", "min_alias_length", "uses")
