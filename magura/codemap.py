"""Read a svitovyd map (.svitovyd/<name>/map.txt; find_map) — Magura reads it, never builds it.

    path/to/file.py
      defines : Name(ln:10), other(ln:52)
      links  → path/to/target.py (import,expr:Name, call:other)

A file's `links → target (kind:name)` lines say the file uses `name`, which `target`
defines. So for every defined name: the files that define it and the files that use it.
"""
import re
from collections import defaultdict

_DEF = re.compile(r"([^\s,(][^,(]*?)\(ln:(\d+)\)")
_LINK = re.compile(r"^\s+links\s+\S+\s+(.+?)\s+\((.*)\)\s*$")


def split_identifier(name):
    """camelCase / PascalCase / snake_case / kebab-case -> lowercase subwords of 2+ letters
    (as svitovyd's _split_identifier: RuleIndex, rule_index -> rule, index)."""
    out = []
    for part in re.split(r"[_\-\s.]+", name):
        if not part:
            continue
        s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", part)
        s = re.sub(r"([a-z\d])([A-Z])", r"\1_\2", s)
        out.extend(w.lower() for w in s.split("_") if len(w) >= 2)
    return list(dict.fromkeys(out))


def _norm(path):
    return path.strip().replace("\\", "/")


class CodeMap:
    def __init__(self):
        self.defines = defaultdict(dict)      # file -> {name: line}
        self.definers = defaultdict(set)      # name -> files defining it
        self.users = defaultdict(set)         # name -> files using it (a link to its definer)
        self.links = defaultdict(set)         # name -> {(user file, target file, kinds)} — a depth-3 map
        self.files = set()                    # resolves calls: (call:getSeverity) -> the file defining it

    @classmethod
    def load(cls, path, needles=None):
        """needles: lowercase words a line must all hold to be read beyond the file headers —
        a depth-3 map is 65 MB on SonarQube, and a trace needs only the lines naming its field."""
        m = cls()
        current = None
        with open(path, encoding="utf-8", errors="replace") as f:
            for raw in f:
                line = raw.rstrip("\n")
                if not line.strip() or line.startswith("#"):
                    continue
                if needles and line[0].isspace():
                    low = line.lower()
                    if not all(n in low for n in needles):
                        continue
                if not line[0].isspace():
                    current = _norm(line)
                    m.files.add(current)
                    continue
                if current is None:
                    continue
                stripped = line.strip()
                if stripped.startswith("defines"):
                    for name, ln in _DEF.findall(stripped.partition(":")[2]):
                        name = name.strip()
                        m.defines[current][name] = int(ln)
                        m.definers[name].add(current)
                    continue
                lk = _LINK.match(line)
                if lk:
                    target = _norm(lk.group(1))
                    kinds = ""
                    for entry in lk.group(2).split(","):
                        entry = entry.strip()
                        if ":" in entry:
                            k, name = entry.rsplit(":", 1)
                            name = name.strip()
                            m.users[name].add(current)
                            m.links[name].add((current, target, (kinds + "," + k).strip(",")))
                            kinds = ""
                        else:
                            kinds = (kinds + "," + entry).strip(",")   # "call,expr:getSeverity"
        return m

    def names(self):
        return self.definers.keys()

    def file_count(self, name):
        return len(self.definers.get(name, set()) | self.users.get(name, set()))


def find_map(root="."):
    """The svitovyd map of a folder: <root>/.svitovyd/<name>/map.txt — the one named like the folder, else
    the first by name; a map written before the .<tool>/<name>/ rule (.svitovyd/map.txt) still read.
    (A copy of svitovyd.layout.find_map: this tool does not import svitovyd for it.) None when there is none."""
    import os as _os
    import re as _re
    d = _os.path.join(_os.path.abspath(root), ".svitovyd")
    if not _os.path.isdir(d):
        return None
    found = [_os.path.join(d, n, "map.txt") for n in sorted(_os.listdir(d)) if _os.path.isfile(_os.path.join(d, n, "map.txt"))]
    own = _re.sub(r"[^A-Za-z0-9._-]", "_", _os.path.basename(_os.path.abspath(root))).strip("._-")
    for p in found:
        if _os.path.basename(_os.path.dirname(p)) == own:
            return p
    if found:
        return found[0]
    old = _os.path.join(d, "map.txt")
    return old if _os.path.isfile(old) else None
