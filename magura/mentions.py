"""Mentions of a field, line by line, and the kind of each (MAGURA.md §4.1).

A name is the field's when its words, without accessor words (get, set, is, has, with, …),
are the field's words: `severity` -> severity, getSeverity, setSeverity, SEVERITY,
"severity", #{severity}. A name with more words (manualSeverity, ISSUE_SEVERITY) is a
*related* name: listed apart, never mixed into the field's line.

Kinds, by lexical rules for Java, MyBatis XML, SQL, protobuf (first match wins):
definition (a field, a column, a schema key), consumption (a condition, a comparison, WHERE,
ORDER BY…), copy (the same name both sides: setX(y.getX()), `x as x`), transformation
(another name takes it: setUserSeverity(…getSeverity())), output (a log, a response
builder), unknown (anything else — for a person or for jev, never guessed).
"""
import os
import re

from .codemap import split_identifier
from .image import stem
from .layers import DEFAULT_RULES, layer_of

ACCESSOR = {"get", "set", "is", "has", "with", "add", "new", "to", "from", "of", "remove", "put", "the", "this"}
EXTS = {".java", ".kt", ".xml", ".sql", ".ddl", ".proto", ".py", ".js", ".ts", ".tsx", ".jsx", ".html", ".ftl",
        ".properties", ".yml", ".yaml", ".groovy", ".scala", ".cs", ".go", ".rb"}
SKIP_DIRS = {".git", ".1bcoder", ".simargl", ".gamayun", ".svitovyd", ".mokosh", ".magura", "node_modules",
             "__pycache__", "build", "dist", "target", ".gradle", ".idea", ".vscode", "venv", ".venv"}
_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_TYPES = r"(?:CHARACTER|VARCHAR|CHAR|INTEGER|INT|BIGINT|SMALLINT|BOOLEAN|TIMESTAMP|DATE|DOUBLE|DECIMAL|NUMERIC|TEXT|BLOB|CLOB|BINARY)"


def core_words(name):
    return [stem(w) for w in split_identifier(name) if w not in ACCESSOR]


def classify_name(token, field):
    """'field' (the field's own name), 'related' (more words around it) or None."""
    fw = core_words(field)
    tw = core_words(token)
    if not tw or not set(fw) <= set(tw):
        return None
    return "field" if tw == fw else "related"


_COMMENT = re.compile(r"^(?://|/\*|\*|#|<!--|--)")


def is_type_name(token):
    """Severity (a class, an enum) is not the field severity: PascalCase is a type;
    camelCase, snake_case and UPPER_CASE are values."""
    return token[0].isupper() and not token.isupper() and "_" not in token


_JVM = (".java", ".kt", ".groovy", ".scala", ".cs")
_STRING = re.compile(r"\"((?:[^\"\\]|\\.)*)\"")


def prose_free(line, ext):
    """A line without the text of its string literals, except a literal that is a single name
    ("severity" — a key, a column): a word in a description is no mention of the field."""
    if ext not in _JVM + (".py", ".js", ".ts", ".tsx", ".jsx"):
        return line
    return _STRING.sub(lambda m: m.group(0) if re.fullmatch(r"\w+", m.group(1)) else '""', line)


def kind_of(line, names, ext, field=None):
    """The kind of a line for the field's names on it (MAGURA.md §4.1)."""
    s = line.strip()
    low = s.lower()
    alt = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
    plain = [n for n in names if not n.lower().startswith(("get", "set", "is", "has"))]
    palt = "|".join(re.escape(n) for n in sorted(plain, key=len, reverse=True)) or alt
    cap = "".join(w.capitalize() for w in split_identifier(field)) if field else ""
    if ext == ".properties":
        return "output"                # i18n: a label a person reads
    # definition: a declared field, a column, a schema key
    if re.search(r"\b\w+\s*=\s*\"(?:%s)\"\s*;" % alt, s, re.I):
        return "definition"            # a key's name: ATTRIBUTE_SEVERITY = "severity"
    if ext in (".java", ".kt", ".groovy", ".scala", ".cs") and re.match(
            r"^(?:@\w+\s+)*(?:private|protected|public)\s+(?:(?:static|final|transient|volatile)\s+)*"
            r"[\w<>\[\],.? ]+\s+(?:%s)\s*(?:;|=[^=])" % palt, s):
        return "definition"            # a field of a class: it has an access modifier
    if ext in _JVM and cap and re.match(
            r"^(?:@\w+\s+)*(?:(?:private|protected|public|static|final|abstract)\s+)*[\w<>\[\],.? ]+\s+"
            r"(?:get|is)%s\s*\(\s*\)" % re.escape(cap), s):
        return "definition"            # its accessor: public String getSeverity()
    if ext in _JVM and cap and re.match(
            r"^(?:@\w+\s+)*(?:(?:private|protected|public|static|final|abstract)\s+)*[\w<>\[\],.? ]+\s+"
            r"(?:set|with)%s\s*\([^)]*\)\s*\{?$" % re.escape(cap), s):
        return "definition"            # its setter: public Dto withSeverity(String severity) {
    if re.search(r"(?:setColumnName|ColumnDefBuilder)\(\s*\"(?:%s)\"" % alt, s, re.I):
        return "definition"
    if ext in (".sql", ".ddl") and re.search(r"\"?(?:%s)\"?\s+%s" % (alt, _TYPES), s, re.I):
        return "definition"
    if ext == ".proto" and re.search(r"[\w.]+\s+(?:%s)\s*=\s*\d+\s*;" % alt, s):
        return "definition"
    if ext == ".py" and re.match(r"^(?:%s)\s*=\s*\w+\.\w*Field\(" % palt, s):
        return "definition"
    # consumption: the value decides something
    if re.search(r"\b(?:if|while|switch|case|assert)\b|==|!=|\.equals\(|\.equalsIgnoreCase\(|compareTo\(|"
                 r"\.contains\(|\?[^?]*:|>=|<=|\s[<>]\s|\bfilter\(|\bsort\w*\(|\bcomparing\(", s):
        return "consume"
    if ext in (".xml", ".sql") and re.search(r"\b(?:where|and|or|order\s+by|group\s+by|having|in|when)\b|test=", low):
        return "consume"
    # copy: the same name on both sides
    m = re.search(r"\.set(\w+)\((.*)\)", s)
    if m and m.group(1).lower() in {n.lower().removeprefix("set").removeprefix("get") for n in names}:
        rhs = m.group(2)
        if re.search(r"\b(?:get|is)?(?:%s)\b" % "|".join(re.escape(core) for core in {m.group(1)}), rhs, re.I) \
                or re.match(r"^\s*\w+\s*$", rhs):
            return "copy"
        return "transform"
    if ext in (".xml", ".sql") and re.search(r"\b\w*\.?(?:%s)\s+as\s+(?:%s)\b" % (alt, alt), s, re.I):
        return "copy"
    if ext in (".xml", ".sql") and re.fullmatch(r"(?:\w+\.)?(?:%s)\s*,?" % alt, s, re.I):
        return "copy"                  # a column in a SELECT list: read into the result
    if re.search(r"(?:this\.)?(?:%s)\s*=\s*[\w.]*\b(?:get|is)?(?:%s)(?:\(\))?\s*;" % (palt, alt), s, re.I):
        return "copy"                  # the same name both sides: this.severity = issue.severity()
    if ext in _JVM and re.search(r"\w+\s*\([^()]*\b[\w<>\[\].]+\s+(?:%s)\s*[,)]" % palt, s) \
            and not re.search(r"=|\breturn\b|\bnew\b", s.split("(", 1)[0]):
        return "copy"                  # a parameter: the value enters a method under its name
    if re.search(r"#\{(?:%s)\}" % alt, s) or re.search(r"this\.(\w+)\s*=\s*\1\s*;", s) \
            or re.search(r"<result\s+property=\"(?:%s)\"" % alt, s, re.I):
        return "copy"
    # transformation: another name takes the value
    m = re.search(r"\.(?:set|with|put)(\w+)\((.*)", s)
    if m and re.search(r"\b(?:%s)\b" % alt, m.group(2)) and classify_name(m.group(1), "".join(names[:1])) != "field":
        return "transform"
    m = re.match(r"^(?:[\w<>\[\]., ]+\s+)?(\w+)\s*=[^=](.*)", s)
    if m and re.search(r"\b(?:%s)\b" % alt, m.group(2)) and not re.search(r"\b(?:%s)\b" % alt, m.group(1)):
        return "transform"             # another name takes the field's value
    if m and re.fullmatch(r"(?:%s)" % alt, m.group(1)) and re.search(r"\b(?:%s)\b" % alt, m.group(2)):
        return "transform"             # computed from itself: severity = valueOf(getSeverity()).ordinal() + 1
    if m and re.fullmatch(r"(?:%s)" % alt, m.group(1)) and not re.search(r"\b(?:%s)\b" % alt, m.group(2)):
        return "transform"             # the field takes another value: severity = verify(properties)
    # output: a log, a printed or serialized value
    if re.search(r"\b(?:LOG|LOGGER|log|logger)\.\w+\(|System\.out|print\(|\.write\w*\(|json\.\w+\(", s):
        return "output"
    return "unknown"


def _git_grep(root, words):
    """Files holding a word of the field (case-insensitive), from git — or None."""
    if not os.path.isdir(os.path.join(root, ".git")):
        return None
    import subprocess
    cmd = ["git", "grep", "-l", "-i", "-I"] + sum((["-e", w] for w in words), [])
    try:
        p = subprocess.run(cmd, cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=300)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return {l.strip().replace("\\", "/") for l in p.stdout.splitlines() if l.strip()} if p.returncode in (0, 1) else None


def files(root, rules=DEFAULT_RULES, include_tests=False, only=None):
    if only is not None:
        for rel in sorted(only):
            ext = os.path.splitext(rel)[1].lower()
            layer = layer_of(rel, rules)
            if ext in EXTS and (include_tests or layer != "test")                     and not any(part in SKIP_DIRS or part.startswith(".") for part in rel.split("/")):
                yield rel, ext, layer
        return
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith("."))
        for fn in sorted(filenames):
            if fn.startswith("."):                 # no dot path in any tool
                continue
            ext = os.path.splitext(fn)[1].lower()
            if ext not in EXTS:
                continue
            rel = os.path.relpath(os.path.join(dirpath, fn), root).replace("\\", "/")
            layer = layer_of(rel, rules)
            if layer == "test" and not include_tests:
                continue
            yield rel, ext, layer


def mentions(root, field, rules=DEFAULT_RULES, include_tests=False, scope=None):
    """[{file, line, layer, kind, names, related, text}] — every line holding the field's name."""
    out = []
    probe = re.compile("|".join(re.escape(w) for w in core_words(field)), re.I)
    hit = _git_grep(root, core_words(field))
    for rel, ext, layer in files(root, rules, include_tests, hit):
        if scope and scope.lower() not in rel.lower():
            continue
        try:
            with open(os.path.join(root, rel), encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        if not probe.search(text):
            continue
        for i, line in enumerate(text.splitlines(), 1):
            if not probe.search(line):
                continue
            if _COMMENT.match(line.strip()) and ext not in (".sql", ".ddl"):
                continue
            own, rel_names = [], []
            for tok in dict.fromkeys(_IDENT.findall(prose_free(line, ext))):
                if is_type_name(tok):
                    continue
                c = classify_name(tok, field)
                if c == "field":
                    own.append(tok)
                elif c == "related":
                    rel_names.append(tok)
            if own:
                out.append({"file": rel, "line": i, "layer": layer, "kind": kind_of(prose_free(line, ext), own, ext, field),
                            "names": own, "related": rel_names, "text": line.strip()[:200]})
    return out
