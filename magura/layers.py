"""Which layer a file belongs to — by its path, without a build (MAGURA.md §3).

The defaults below are a first guess for Java / Spring / MyBatis projects (SonarQube) and
plain Python ones; a project corrects them in .magura/layers.txt, one rule a line:

    query    */sonar-db-dao/*Mapper.java
    storage  */sonar-db-migration/*

The first rule that matches wins; a project's rules go before the defaults. A layer is a
place in the system, not a state of the code (simrgl HEALTH_EVALUATION.md).
"""
import fnmatch
import os

# the order a value travels: the columns of the picture, left to right (MAGURA.md §3, §5)
ORDER = ["ingress", "dto", "transform", "entity", "logic", "query", "storage", "output", "test"]

DEFAULT_RULES = [
    ("test", "*/src/test/*"), ("test", "*/src/it/*"), ("test", "*/src/testfixtures/*"), ("test", "*/test/*"),
    ("test", "*/tests/*"), ("test", "*Test.java"), ("test", "*_test.py"), ("test", "*/test_*.py"),
    ("storage", "*/sonar-db-migration/*"), ("storage", "*/migration/*"), ("storage", "*/migrations/*"),
    ("storage", "*.ddl"), ("storage", "*/schema*.sql"), ("storage", "*/db/migrate/*"),
    ("query", "*Mapper.xml"), ("query", "*/sonar-db-dao/*Mapper.java"), ("query", "*Dao.java"),
    ("query", "*Repository.java"), ("query", "*.sql"), ("query", "*/dao/*"),
    ("dto", "*Dto.java"), ("dto", "*Request.java"), ("dto", "*/dto/*"), ("dto", "*Packet.java"),
    ("dto", "*Payload.java"), ("dto", "*/forms.py"), ("dto", "*/serializers.py"),
    ("output", "*.proto"), ("output", "*.html"), ("output", "*.ftl"), ("output", "*.properties"),
    ("output", "*ResponseFormat*.java"), ("output", "*Response.java"), ("output", "*/templates/*"),
    ("transform", "*Converter.java"), ("transform", "*Assembler.java"), ("transform", "*Formatter.java"),
    ("transform", "*Mapper.java"),
    ("ingress", "*/ws/*Action.java"), ("ingress", "*Controller.java"), ("ingress", "*Listener.java"),
    ("ingress", "*Endpoint.java"), ("ingress", "*/views.py"), ("ingress", "*/urls.py"),
    ("entity", "*/models.py"), ("entity", "*/entity/*"), ("entity", "*/domain/*"), ("entity", "*/model/*"),
]


def load_rules(root="."):
    """The project's rules (.magura/layers.txt) first, then the defaults."""
    rules = []
    path = os.path.join(root, ".magura", "layers.txt")
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.split("#", 1)[0].strip()
                if line:
                    layer, _, pat = line.partition(" ")
                    if pat.strip():
                        rules.append((layer.strip(), pat.strip()))
    return rules + DEFAULT_RULES


def layer_of(path, rules=DEFAULT_RULES):
    p = "/" + path.replace("\\", "/").lstrip("/")
    for layer, pat in rules:
        if fnmatch.fnmatchcase(p, pat if pat.startswith(("*", "/")) else "*/" + pat):
            return layer
    return "logic"
