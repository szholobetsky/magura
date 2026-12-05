"""Read a 1bcoder glossary folder (.1bcoder/glossary/<project>/): one <term>.md per term.

    # term
    DEFINITION:
    ...
    SYNONYM:
    - other name
    SEEN:
    - file: path:line

Magura reads it, never writes it. A --terms-only glossary has names and SEEN only.
"""
import os
import re

_SKIP = {"glossary.md", "_contents.md", "index.md", "readme.md"}
_SECTION = re.compile(r"^([A-Z][A-Z ]+):\s*(.*)$")


class Term:
    def __init__(self, name, definition="", synonyms=(), seen=()):
        self.name, self.definition = name, definition
        self.synonyms, self.seen = list(synonyms), list(seen)

    def __repr__(self):
        return f"Term({self.name!r})"


def read_term(path):
    name = os.path.splitext(os.path.basename(path))[0]
    sections, current = {}, None
    with open(path, encoding="utf-8", errors="replace") as f:
        for raw in f:
            line = raw.rstrip("\n")
            if line.startswith("# ") and not sections:
                name = line[2:].strip() or name
                continue
            m = _SECTION.match(line.strip())
            if m and m.group(1).strip() in ("DEFINITION", "FACTS", "LINK", "SYNONYM", "SEEN", "HISTORY", "KIND"):
                current = m.group(1).strip()
                sections.setdefault(current, [])
                if m.group(2):
                    sections[current].append(m.group(2))
                continue
            if current and line.strip():
                sections[current].append(line.strip())
    items = lambda key: [l[2:].strip() if l.startswith("- ") else l for l in sections.get(key, [])]
    seen = [s[5:].strip() if s.startswith("file:") else s for s in items("SEEN")]
    return Term(name, " ".join(sections.get("DEFINITION", [])).strip(), items("SYNONYM"), seen)


def load(folder):
    terms = []
    for fname in sorted(os.listdir(folder)):
        if fname.endswith(".md") and fname.lower() not in _SKIP and not fname.startswith("_"):
            terms.append(read_term(os.path.join(folder, fname)))
    return terms
