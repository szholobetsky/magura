"""Arrows between files (MAGURA.md §4.2), from the field's mentions and the code itself — no
build, no call graph. A svitovyd map of depth 2 knows classes, not their methods, so the links
of a field are read from the files:

1. Java -> Java. A file that defines the field (a field, its getter or setter) is a class
   (Foo.java -> Foo). Another file that mentions the field and imports Foo, or lies in Foo's
   package, reads it (getter, plain name: Foo -> reader) or writes it (setter: writer -> Foo).
2. Through the database. A column defined in storage (DDL, a migration) and the same column in a
   query (MyBatis XML, SQL): SELECT / WHERE / `as` read it (storage -> query); `#{x}` in an
   INSERT or UPDATE writes it (query -> storage).
3. MyBatis XML <-> its classes. A mapper names its classes (resultType, parameterType, type=):
   a read in the XML goes on into them (query -> dto), a `#{x}` comes from them (dto -> query).

Each arrow carries its evidence (file:line); a person can drop a wrong one (MAGURA.md §7).
"""
import os
import re
from collections import defaultdict

_IMPORT = re.compile(r"^\s*import\s+(?:static\s+)?([\w.]+)\s*;", re.M)
_PACKAGE = re.compile(r"^\s*package\s+([\w.]+)\s*;", re.M)
_XML_TYPE = re.compile(r"(?:resultType|parameterType|type|javaType|ofType)\s*=\s*\"([\w.]+)\"")
_JVM = (".java", ".kt", ".groovy", ".scala")


def _read(root, rel, cache):
    if rel not in cache:
        try:
            with open(os.path.join(root, rel), encoding="utf-8", errors="replace") as f:
                cache[rel] = f.read()
        except OSError:
            cache[rel] = ""
    return cache[rel]


def _class_of(rel):
    return os.path.splitext(os.path.basename(rel))[0]


def _snake(name):
    return re.sub(r"(?<=[a-z0-9])([A-Z])", r"_\1", name).lower()


def _table_of(root, m, cache):
    """The table a storage definition belongs to, or None: the CREATE TABLE above it in a DDL; in a
    migration the table it names (TABLE_NAME = "x", newTableBuilder("x"), tableName("x")) or its
    class (CreateIssuesTable -> issues)."""
    text = _read(root, m["file"], cache)
    if m["file"].endswith((".ddl", ".sql")):
        above = "\n".join(text.splitlines()[:m["line"]])
        hits = re.findall(r"create\s+table\s+\"?(\w+)\"?", above, re.I)
        return hits[-1].lower() if hits else None
    hit = re.search(r"(?:TABLE_NAME\s*=\s*|newTableBuilder\(\s*|[tT]ableName\(\s*|table\(\s*)\"(\w+)\"", text)
    if hit:
        return hit.group(1).lower()
    cls = re.match(r"(?:Create|Add\w+To|Alter)?(\w+?)(?:Table)?$", _class_of(m["file"]))
    return _snake(cls.group(1)) if cls else None


def _is_write(m):
    return bool(re.search(r"\.set[A-Z]\w*\(", m["text"])) and any(n.lower().startswith("set") for n in m["names"]) \
        or (m["file"].endswith((".xml", ".sql")) and "#{" in m["text"])


def arrows_between(root, ms):
    """[{"from", "to", "how", "at"}] — file to file; at = the evidence lines."""
    cache = {}
    found = defaultdict(list)                        # (from, to, how) -> [file:line]

    # 1. Java -> Java
    definers = {}                                    # class name -> its file
    for m in ms:
        if m["kind"] == "definition" and m["file"].endswith(_JVM):
            definers[_class_of(m["file"])] = m["file"]
    pkg_of = {}
    for f in set(definers.values()) | {m["file"] for m in ms if m["file"].endswith(_JVM)}:
        p = _PACKAGE.search(_read(root, f, cache))
        pkg_of[f] = p.group(1) if p else ""
    for m in ms:
        f = m["file"]
        if not f.endswith(_JVM) or m["kind"] == "definition":
            continue
        text = _read(root, f, cache)
        imported = {i.rsplit(".", 1)[-1] for i in _IMPORT.findall(text)}
        for cls, df in definers.items():
            if df == f:
                continue
            if cls in imported or (pkg_of.get(df) and pkg_of.get(df) == pkg_of.get(f) and re.search(r"\b%s\b" % cls, text)):
                key = (f, df, "writes") if _is_write(m) else (df, f, "reads")
                found[key].append(f"{f}:{m['line']}")

    # 2. storage <-> query by the column — and by its table: `severity` is a column of several
    # tables, and a query reads the one it names (issues i … i.severity)
    storage = [m for m in ms if m["layer"] == "storage" and m["kind"] == "definition"]
    tables = {id(s): _table_of(root, s, cache) for s in storage}
    for m in ms:
        if m["layer"] != "query" or not m["file"].endswith((".xml", ".sql")):
            continue
        qtext = _read(root, m["file"], cache).lower()
        for s in storage:
            t = tables[id(s)]
            if t and not re.search(r"\b%s\b" % re.escape(t.lower()), qtext):
                continue
            key = (m["file"], s["file"], "writes the column") if _is_write(m) else (s["file"], m["file"], "reads the column")
            found[key].append(f"{m['file']}:{m['line']}")

    # 3. a MyBatis mapper <-> the classes it names
    for m in ms:
        if not m["file"].endswith(".xml") or m["layer"] != "query":
            continue
        for full in set(_XML_TYPE.findall(_read(root, m["file"], cache))):
            cls = full.rsplit(".", 1)[-1]
            df = definers.get(cls)
            if not df:
                continue
            key = (df, m["file"], "maps into the query") if _is_write(m) else (m["file"], df, "maps the result into")
            found[key].append(f"{m['file']}:{m['line']}")

    return [{"from": a, "to": b, "how": how, "at": sorted(set(at))} for (a, b, how), at in found.items()]


def confirmed_by_import(root, arrow, cache=None):
    """A map arrow between two Java files holds when the caller imports the other's class or
    lies in its package (the caller is the side that is not the definer's class)."""
    cache = cache if cache is not None else {}
    a, b = arrow["from"], arrow["to"]
    if not (a.endswith(_JVM) and b.endswith(_JVM)):
        return True
    reader_side = arrow["how"].endswith("read by")
    definer, caller = (a, b) if reader_side else (b, a)
    text = _read(root, caller, cache)
    if _class_of(definer) in {i.rsplit(".", 1)[-1] for i in _IMPORT.findall(text)}:
        return True
    p1, p2 = _PACKAGE.search(_read(root, definer, cache)), _PACKAGE.search(text)
    return bool(p1 and p2 and p1.group(1) == p2.group(1))


def map_arrows(codemap, field, files=None):
    """Arrows from a svitovyd map of depth 3: its links name the call and the file that defines
    it (call:getSeverity -> RuleForIndexingDto.java). A getter read is target -> caller, a setter
    call is caller -> target. files: keep the arrows that touch them (the field's mentions)."""
    from .mentions import classify_name, is_type_name
    out = defaultdict(list)
    for name, pairs in codemap.links.items():
        if is_type_name(name) or classify_name(name, field) != "field":
            continue                             # Severity (a class) is not the field severity
        write = name.lower().startswith(("set", "with", "put"))
        for user, target, kinds in pairs:
            if user == target or (files is not None and user not in files and target not in files):
                continue
            if "call" not in kinds and "ref" not in kinds and "import" not in kinds:
                continue                         # a bare word (expr) is no use of the field
            key = (user, target, f"calls {name}") if write else (target, user, f"{name} read by")
            out[key].append(user)
    return [{"from": a, "to": b, "how": how, "at": sorted(set(at))} for (a, b, how), at in out.items()]


_COCHANGE = re.compile(r"^file:(\S+) :: co_changes_with :: file:(\S+)\s+\[src: n=(\d+);g2=([\d.]+);lift=([\d.]+)\]")


def history_bridges(files, gamayun_dir, min_n=2):
    """Bridges of the history (MAGURA.md §4.2, 5): two files that both mention the field and were
    changed together by past tasks (gamayun's co_changes_with: n tasks, G², lift). No direction —
    the history says they go together, not which way the value runs; the layers order them."""
    path = os.path.join(gamayun_dir, "triples.txt")
    if not os.path.isfile(path):
        return []
    want = set(files)
    out = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if " co_changes_with " not in line:
                continue
            m = _COCHANGE.match(line)
            if m and m.group(1) in want and m.group(2) in want and int(m.group(3)) >= min_n:
                out.append({"a": m.group(1), "b": m.group(2), "n": int(m.group(3)),
                            "g2": float(m.group(4)), "lift": float(m.group(5))})
    return sorted(out, key=lambda x: -x["g2"])


def layer_flow(arrows, layer_of_file):
    """How many file arrows go from one layer to another: {(from layer, to layer): n}."""
    out = defaultdict(int)
    for a in arrows:
        out[(layer_of_file.get(a["from"], "?"), layer_of_file.get(a["to"], "?"))] += 1
    return dict(out)
