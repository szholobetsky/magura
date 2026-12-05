"""Mentions of a field: layers by path, kinds by lexical rules (real SonarQube lines)."""
import pytest

from magura.layers import layer_of
from magura.mentions import classify_name, kind_of, mentions, prose_free
from magura.trace import arrows_of, trace, verdict


@pytest.mark.parametrize("path,layer", [
    ("server/sonar-db-dao/src/main/java/org/sonar/db/issue/IssueDto.java", "dto"),
    ("server/sonar-db-dao/src/main/resources/org/sonar/db/issue/IssueMapper.xml", "query"),
    ("server/sonar-db-migration/src/main/java/org/sonar/x/CreateInitialSchema.java", "storage"),
    ("server/sonar-webserver-webapi/src/main/java/org/sonar/server/issue/ws/SetSeverityAction.java", "ingress"),
    ("sonar-ws/src/main/protobuf/ws-issues.proto", "output"),
    ("server/sonar-db-dao/src/test/java/org/sonar/db/issue/IssueDtoTest.java", "test"),
    ("server/sonar-ce/src/main/java/org/sonar/ce/Something.java", "logic"),
])
def test_layer_by_path(path, layer):
    assert layer_of(path) == layer


def test_names_of_the_field_types_and_related():
    assert classify_name("getSeverity", "severity") == "field"
    assert classify_name("SEVERITY", "severity") == "field"
    assert classify_name("manualSeverity", "severity") == "related"
    assert classify_name("status", "severity") is None


@pytest.mark.parametrize("line,names,ext,kind", [
    ("private String severity;", ["severity"], ".java", "definition"),
    ("public String getSeverity() {", ["getSeverity"], ".java", "definition"),
    ("public IssueCountDimensionDto withSeverity(String severity) {", ["withSeverity", "severity"], ".java", "definition"),
    ('public static final String ATTRIBUTE_SEVERITY = "severity";', ["severity"], ".java", "definition"),
    ('.addColumn(newVarcharColumnDefBuilder().setColumnName("severity").setLimit(40).build())', ["severity"], ".java", "definition"),
    ('"SEVERITY" CHARACTER VARYING(10),', ["SEVERITY"], ".ddl", "definition"),
    ("optional sonarqube.ws.commons.Severity severity = 3;", ["severity"], ".proto", "definition"),
    ("if (issueDto.isManualSeverity() && issueDto.getSeverity() != null) {", ["getSeverity"], ".java", "consume"),
    ("when i.severity = 'MINOR' then 2", ["severity"], ".xml", "consume"),
    ("dto.setSeverity(firstNonNull(activeRule.getSeverity(), x));", ["setSeverity", "getSeverity"], ".java", "copy"),
    ("i.severity as severity,", ["severity"], ".xml", "copy"),
    ("ii.severity,", ["severity"], ".xml", "copy"),
    ("this.severity = issue.severity();", ["severity"], ".java", "copy"),
    ("issueBuilder.setUserSeverity(Common.Severity.valueOf(issueDto.getSeverity()));", ["getSeverity"], ".java", "transform"),
    ("String severity = verifySeverityParameter(properties);", ["severity"], ".java", "transform"),
    ("int severity = Severity.valueOf(issue.getSeverity()).ordinal() + 1;", ["severity", "getSeverity"], ".java", "transform"),
    ("coding_rules.facet.severities=Default Severity", ["severities"], ".properties", "output"),
])
def test_kind_of_real_lines(line, names, ext, kind):
    assert kind_of(prose_free(line, ext), names, ext, "severity") == kind


def test_a_word_in_a_description_is_not_a_mention():
    assert prose_free('.setDescription("Rule impacts severity")', ".java") == '.setDescription("")'
    assert prose_free('x = "severity";', ".java") == 'x = "severity";'


def _project(tmp_path, files):
    for rel, text in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return str(tmp_path)


def test_trace_and_a_field_written_only(tmp_path):
    root = _project(tmp_path, {
        "src/main/java/a/KycDto.java": "class KycDto {\n  private int weight;\n  public int getWeight() {\n"
                                       "    return weight;\n  }\n}\n",
        "src/main/java/a/KycMapper.java": "class KycMapper {\n  void map() {\n    user.setWeight(p.getWeight());\n  }\n}\n",
        "src/main/java/a/AgeCheck.java": "class AgeCheck {\n  boolean ok() {\n    return age < 18;\n  }\n}\n",
        "src/test/java/a/KycDtoTest.java": "class T { void t() { if (dto.getWeight() > 1) {} } }\n",
    })
    t = trace(root, "weight")
    assert t["files"] == 2                     # the test layer left out
    assert t["table"][("dto", "definition")] == 2 and t["table"][("transform", "copy")] == 1
    assert verdict(t).startswith("written only")
    assert verdict(trace(root, "weight", include_tests=True)).startswith("used")


def test_arrows_inside_a_line():
    m = {"kind": "transform", "text": "issueBuilder.setUserSeverity(Common.Severity.valueOf(issueDto.getSeverity()));"}
    assert ("severity", "userSeverity") in arrows_of(m, "severity")
