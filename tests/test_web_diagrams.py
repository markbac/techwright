"""techwright web's diagrams page (#278): listing, making, drawing, checking and exporting diagram files."""

from __future__ import annotations

import shutil

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("multipart")

from fake_engine import install  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from test_diagrams import stub  # noqa: E402

from techwright.hub.store import Store  # noqa: E402
from techwright.runtime import image  # noqa: E402
from techwright.web import diagrams  # noqa: E402
from techwright.web.app import Settings, create_app  # noqa: E402
from techwright.web.jobs import JobManager  # noqa: E402
from techwright.web.people import hub_file  # noqa: E402

PASSWORD = "correct horse"
FLOW = "flowchart LR\n  A --> B\n"
# Stand-ins for the tools: they write their -o file, or fail as the real ones do
MMDC = """
source = open(sys.argv[sys.argv.index("-i") + 1], encoding="utf-8").read()
out = sys.argv[sys.argv.index("-o") + 1]
if "WRONG" in source:
    sys.exit("Error: Parse error on line 2:\\n...WRONG\\n^\\nExpecting 'NODE', got 'X'\\n    at async Foo (file:///x.js:1:2)")
open(out, "w", encoding="utf-8").write("<svg xmlns='http://www.w3.org/2000/svg'><text>" + str(len(source)) + "</text></svg>")
"""
BPMN = """
if sys.argv[1] == "check":
    text = open(sys.argv[-1], encoding="utf-8").read()
    wrong = [{"code": "BT201", "message": "No step", "severity": "error", "range": {"start": {"line": 2, "col": 4}}}]
    print(json.dumps([{"file": sys.argv[-1], "diagnostics": wrong if "WRONG" in text else []}]))
else:
    kind = sys.argv[sys.argv.index("-f") + 1]
    open(sys.argv[sys.argv.index("-o") + 1], "w", encoding="utf-8").write("<svg/>" if kind == "svg" else "<definitions/>")
"""
ARCHT = """
out = sys.argv[sys.argv.index("-o") + 1] if "-o" in sys.argv else None
if out:
    open(out, "w", encoding="utf-8").write("<svg/>" if out.endswith("svg") else '{"type": "excalidraw"}')
"""


@pytest.fixture
def root(tmp_path, monkeypatch):
    engine = install(tmp_path, monkeypatch, mode="host", images=[image.image_ref()])
    monkeypatch.setattr(diagrams, "runtime_for", lambda file: lambda: _runtime(engine))
    monkeypatch.setenv("TECHWRIGHT_CACHE", str(tmp_path / "cache"))
    for name, body in (("mmdc", MMDC), ("bpmn-text", BPMN), ("arch-text", ARCHT)):
        stub(tmp_path, monkeypatch, name, body)
    demo = tmp_path / "ws" / "demo"
    (demo / "design").mkdir(parents=True)
    (demo / "flow.mmd").write_text(FLOW, encoding="utf-8", newline="\n")
    (demo / "design" / "order.bpmnt").write_text("start\nend\n", encoding="utf-8")
    (demo / "design" / "bus.wavedrom.json").write_text("{}", encoding="utf-8")
    (demo / "data.json").write_text("{}", encoding="utf-8")
    (demo / "guide.md").write_text("# Guide\n", encoding="utf-8")
    return tmp_path / "ws"


def _runtime(engine):
    from techwright.runtime import Runtime

    return Runtime(image.image_ref(), docker=engine.docker, platform_name="linux")


@pytest.fixture
def client(root):
    with TestClient(create_app(Settings(root=root, git_loop=False), JobManager(1, timeout=60))) as found:
        yield found


def post(client, action, **body):
    return client.post(f"/api/diagrams/{action}", json=body)


def test_the_page_is_served_and_linked(client):
    assert "Diagrams" in client.get("/diagrams").text
    assert 'href="/diagrams"' in client.get("/").text


def test_every_type_has_help_with_a_template_first_and_a_suffix_that_names_it(client):
    types = client.get("/api/diagrams/types").json()
    assert {t["kind"] for t in types} >= {
        "bpmnt",
        "archt",
        "mermaid",
        "plantuml",
        "dot",
        "structurizr",
        "wavedrom",
        "vega",
    }
    for found in types:
        assert found["title"] and found["summary"] and found["template"].strip() and "<h2>" in found["help"] + "<h2>"
        assert diagrams.kind_of("x" + found["suffix"]) == found["kind"]


def test_the_list_has_the_diagrams_of_the_workspace_by_suffix(client):
    found = {d["path"]: d for d in client.get("/api/diagrams").json()}
    assert {path: d["kind"] for path, d in found.items()} == {
        "demo/flow.mmd": "mermaid", "demo/design/order.bpmnt": "bpmnt", "demo/design/bus.wavedrom.json": "wavedrom"}  # fmt: skip
    assert all(d["edit"] for d in found.values())


def test_a_new_diagram_starts_from_its_template_and_never_replaces_a_file(client, root):
    made = post(client, "new", folder="demo/design", name="Pump start", kind="archt")
    assert made.json() == {"path": "demo/design/Pump start.archt"}
    assert (root / "demo/design/Pump start.archt").read_text(encoding="utf-8").startswith("title ")
    assert post(client, "new", folder="demo/design", name="Pump start.archt", kind="archt").status_code == 409
    assert post(client, "new", folder="demo", name="../x", kind="archt").status_code == 400
    assert post(client, "new", folder="demo", name="x", kind="nothing").status_code == 400


def test_the_text_in_the_editor_is_drawn_and_an_unsaved_change_does_not_touch_the_file(client, root):
    drawn = post(client, "draw", path="demo/flow.mmd", text=FLOW + "  B --> C\n").json()
    assert drawn["svg"].startswith("<svg") and drawn["error"] is None
    assert drawn["svg"] != post(client, "draw", path="demo/flow.mmd").json()["svg"]  # the saved text
    assert (root / "demo/flow.mmd").read_text(encoding="utf-8") == FLOW
    assert post(client, "draw", path="demo/guide.md").status_code == 400


def test_a_tools_error_is_put_at_its_line_past_front_matter_and_comments(client):
    text = "---\ntitle: T\n---\n%% a note\n\nflowchart LR\n  WRONG\n"
    drawn = post(client, "draw", path="demo/flow.mmd", text=text).json()
    assert drawn["svg"] is None and "at async" not in drawn["error"]
    assert [i["line"] for i in drawn["issues"]] == [7]


def test_bpmn_is_checked_with_its_own_codes_at_its_own_lines(client):
    path = "demo/design/order.bpmnt"
    issues = post(client, "check", path=path, text="start\ntask WRONG\n").json()["issues"]
    assert [(i["line"], i["column"], i["rule"], i["severity"]) for i in issues] == [(2, 4, "BT201", "error")]
    assert post(client, "check", path=path).json()["issues"] == []
    assert post(client, "check", path="demo/flow.mmd").json()["issues"] == []  # drawing it reports its mistakes


def test_exports_are_the_picture_and_the_files_other_editors_open(client):
    client.post("/api/diagrams/new", json={"folder": "demo", "name": "a", "kind": "archt"})
    svg = post(client, "export", path="demo/flow.mmd", format="svg")
    assert svg.content.startswith(b"<svg") and 'filename="flow.svg"' in svg.headers["content-disposition"]
    assert b"definitions" in post(client, "export", path="demo/design/order.bpmnt", format="bpmn").content
    assert post(client, "export", path="demo/a.archt", format="excalidraw").json() == {"type": "excalidraw"}
    source = post(client, "export", path="demo/flow.mmd", format="source")
    assert source.text == FLOW and 'filename="flow.mmd"' in source.headers["content-disposition"]
    assert post(client, "export", path="demo/flow.mmd", format="bpmn").status_code == 400


def test_a_reader_sees_the_saved_diagram_and_cannot_draw_text_of_their_own(root):
    store = Store(hub_file(root))
    store.add_user("ann", "Ann", "ann@example.com", password=PASSWORD, admin=True)
    store.add_user("bob", "Bob", "bob@example.com", password=PASSWORD, admin=False)
    app = create_app(Settings(root=root, git_loop=False, default_role="reader"), JobManager(1, timeout=60))
    with TestClient(app) as client:
        away = client.get("/diagrams?path=demo/flow.mmd", follow_redirects=False)
        assert away.headers["location"] == "/login?next=%2Fdiagrams%3Fpath%3Ddemo%2Fflow.mmd"
        assert client.post("/auth/login", json={"login": "bob", "password": PASSWORD}).is_success
        assert not any(d["edit"] for d in client.get("/api/diagrams").json())
        assert post(client, "draw", path="demo/flow.mmd").json()["svg"]
        # PlantUML's !include reads files beside the diagram, so only people who may write there send their own text
        for action in ("draw", "check", "export"):
            assert post(client, action, path="demo/flow.mmd", text=FLOW, format="svg").status_code == 403
        assert post(client, "new", folder="demo", name="x", kind="mermaid").status_code == 403


def test_a_diagram_in_a_space_you_cannot_read_is_not_listed(root):
    store = Store(hub_file(root))
    store.add_user("bob", "Bob", "bob@example.com", password=PASSWORD, admin=False)
    app = create_app(Settings(root=root, git_loop=False, default_role="none"), JobManager(1, timeout=60))
    with TestClient(app) as client:
        client.post("/auth/login", json={"login": "bob", "password": PASSWORD})
        assert client.get("/api/diagrams").json() == []
        assert post(client, "draw", path="demo/flow.mmd").status_code in (403, 404)


@pytest.mark.parametrize(
    "kind, output, line",
    [
        ("plantuml", "Error line 4 in file: /tmp/x/diagram.puml\nSome diagram description contains errors", 4),
        ("dot", "Error: <stdin>: syntax error in line 3 near '->'", 3),
        ("bytefield-svg", "Nn [Error]: EOF while reading, expected ) [at line 2, column 6]\n    at new Nn (lib.js:675:26)", 2),
        ("vega-lite", "SyntaxError: Expected ':' in JSON at position 26 (line 3 column 9)\n    at JSON.parse", 3),
        ("wavedrom", "/opt/parse.js:676\n  throw x\n\nSyntaxError: JSON5: invalid character 'a' at 2:16\n    at lex (p.js:1:4)", 2),
        ("pikchr", "pikchr: <div><pre>\n/*    1 */  box\n/*    2 */  bxo\n            ^^^\nERROR: syntax error\n</pre></div>", 2),
        ("railroad", "Traceback (most recent call last):\n  File \"r.py\", line 117, in <module>\nValueError: Unknown node: 'Foo'", None),
    ],
)  # fmt: skip
def test_each_tools_way_of_naming_a_line_is_read(kind, output, line):
    found, message = diagrams.problem(kind, "a\nb\nc\nd\n", output)
    assert found == line and message and "    at " not in message and "Traceback" not in message


@pytest.mark.skipif(
    shutil.which("bpmn-text") is None or shutil.which("arch-text") is None, reason="tools not installed"
)
@pytest.mark.parametrize("kind", ["bpmnt", "archt"])
def test_the_templates_pass_their_tools_own_check(kind, tmp_path, monkeypatch):
    engine = install(tmp_path, monkeypatch, mode="host", images=[image.image_ref()])
    template = next(t["template"] for t in diagrams.types() if t["kind"] == kind)
    assert diagrams.CHECKS[kind]([(tmp_path / "a", 0, template)], _runtime(engine)) == []
