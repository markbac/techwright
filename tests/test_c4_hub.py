"""C4 models in the hub (#248): the DSL read for lines, checks at their line, the model diff, [[c4:…]] links,
the diagrams preview, and arranging views in Structurizr Local through techwright web."""

from __future__ import annotations

import json
import subprocess
import threading
import time
from pathlib import Path

import pytest

from techwright import wiki
from techwright.c4 import check as check_module
from techwright.c4.check import check_model, check_workspace, locate
from techwright.c4.diff import diff, workspace_at
from techwright.c4.dsl import scan, syntax_problem
from techwright.c4.generate import anchor, generate
from techwright.c4.model import workspace_from_dict
from techwright.errors import ToolFailed
from techwright.runtime import ToolResult

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "architecture"

DSL = """workspace "Shop" {
    !identifiers hierarchical

    model {
        // people first
        customer = person "Customer" "Buys things."
        /* a block
           comment = person "Not a person" */
        shop = softwareSystem "Shop" "Sells things." {
            web = container "Web App" "Shows the shop."
            db = container "Database" "Keeps orders." "PostgreSQL"
            web -> db "Reads and writes orders"
        }
        customer -> shop.web
        !include people.dsl
    }

    views {
        container shop "Containers" {
            include *
        }
    }
}
"""


def _element(id_, name, identifier, kind_key="softwareSystems", **more):
    return {"id": id_, "name": name, "properties": {"structurizr.dsl.identifier": identifier}, **more}


def shop_json(*, describe_web: bool = True, rel_description: str = "", extra_system: bool = False) -> dict:
    web = {"id": "3", "name": "Web App", "properties": {"structurizr.dsl.identifier": "shop.web"},
           "relationships": [{"id": "10", "sourceId": "3", "destinationId": "4",
                              "description": "Reads and writes orders"}]}  # fmt: skip
    if describe_web:
        web["description"] = "Shows the shop."
    systems = [{
        "id": "2", "name": "Shop", "description": "Sells things.", "properties": {"structurizr.dsl.identifier": "shop"},
        "containers": [web, {"id": "4", "name": "Database", "description": "Keeps orders.", "technology": "PostgreSQL",
                             "properties": {"structurizr.dsl.identifier": "shop.db"}}],
    }]  # fmt: skip
    if extra_system:
        systems.append({"id": "9", "name": "Payments", "description": "Takes payment.",
                        "properties": {"structurizr.dsl.identifier": "payments"}})  # fmt: skip
    return {
        "name": "Shop",
        "model": {
            "people": [{"id": "1", "name": "Customer", "description": "Buys things.",
                        "properties": {"structurizr.dsl.identifier": "customer"},
                        "relationships": [{"id": "11", "sourceId": "1", "destinationId": "3", "description": rel_description}]}],
            "softwareSystems": systems,
        },
        "views": {"containerViews": [{"key": "Containers", "softwareSystemId": "2",
                                      "elements": [{"id": "1"}, {"id": "3"}, {"id": "4"}]}]},
    }  # fmt: skip


@pytest.fixture
def shop(tmp_path):
    folder = tmp_path / "shop"
    folder.mkdir()
    (folder / "workspace.dsl").write_text(DSL, encoding="utf-8")
    (folder / "people.dsl").write_text(
        'admin = person "Admin" "Runs the shop."\nadmin -> shop "Runs"\n', encoding="utf-8"
    )
    return folder


# --- the DSL, read for its lines ------------------------------------------------------------------------------


def test_the_scan_finds_definitions_with_hierarchical_identifiers_and_includes(shop):
    found = scan(shop / "workspace.dsl")
    where = {d.identifier: (d.kind, d.name, d.file.name, d.line) for d in found.elements}
    assert where == {
        "customer": ("person", "Customer", "workspace.dsl", 6),
        "shop": ("softwareSystem", "Shop", "workspace.dsl", 9),
        "shop.web": ("container", "Web App", "workspace.dsl", 10),
        "shop.db": ("container", "Database", "workspace.dsl", 11),
        "admin": ("person", "Admin", "people.dsl", 1),
    }  # the commented-out person and the container *view* are not definitions
    rels = {(r.source, r.destination): r.line for r in found.relationships}
    assert rels == {("shop.web", "shop.db"): 12, ("customer", "shop.web"): 14, ("admin", "shop"): 2}


def test_the_example_workspace_scans_flat_identifiers():
    found = scan(EXAMPLE / "workspace.dsl")
    assert {"installer", "node", "uplink", "publisher"} <= set(found.identifiers)
    assert found.identifiers["publisher"].line == 14


def test_a_syntax_error_is_placed_in_the_innermost_included_file(shop):
    output = (
        "com.structurizr.dsl.StructurizrDslParserException: Unexpected tokens at line 2 of /work/shop/people.dsl: foo "
        "at line 15 of /work/shop/workspace.dsl: !include people.dsl"
    )
    files = [shop / "workspace.dsl", shop / "people.dsl"]
    problem = syntax_problem(output, shop / "workspace.dsl", files)
    assert (problem.file.name, problem.line, problem.message) == ("people.dsl", 2, "Unexpected tokens")
    assert syntax_problem("nothing useful", shop / "workspace.dsl", files) is None


# --- checks at their line -------------------------------------------------------------------------------------


def test_findings_are_placed_at_the_line_that_defines_what_they_are_about(shop):
    ws = workspace_from_dict(shop_json(describe_web=False))
    issues = locate(check_model(ws, shop / "workspace.dsl"), ws, scan(shop / "workspace.dsl"))
    placed = {(i.rule, i.file.name, i.line) for i in issues}
    assert ("C4001", "workspace.dsl", 10) in placed  # the web app has no description
    assert ("C4002", "workspace.dsl", 10) in placed  # nor a technology
    assert ("C4003", "workspace.dsl", 14) in placed  # customer -> shop.web has no description
    assert all(str(i).startswith(str(i.file)) and f":{i.line}:" in str(i) for i in issues)


class Box:
    """A runtime whose structurizr-cli writes a given workspace JSON, or fails with given output."""

    def __init__(self, data: dict | None = None, error: str | None = None):
        self.data, self.error, self.calls = data, error, []

    def container_path(self, path):
        return Path(path).resolve().as_posix()

    def run(self, argv, **kwargs):
        argv = [str(a) for a in argv]
        self.calls.append(argv)
        if argv[1] == "version":
            return ToolResult(0, "structurizr-cli: 2025.11.09\n", "")
        if self.error:
            raise ToolFailed("structurizr-cli", 1, self.error)
        out = Path(argv[argv.index("-output") + 1])
        fmt = argv[argv.index("-format") + 1]
        if fmt == "json":
            (out / "workspace.json").write_text(json.dumps(self.data), encoding="utf-8")
        else:
            for view in ("Containers",):
                (out / f"structurizr-{view}.puml").write_text("@startuml\nA -> B\n@enduml\n", encoding="utf-8")
        return ToolResult(0, "", "")


def test_a_workspace_that_does_not_read_is_one_finding_at_its_line(shop, tmp_path):
    error = ("Exception in thread main\ncom.structurizr.dsl.StructurizrDslParserException: The destination element "
             '"b" does not exist at line 12 of /x/shop/workspace.dsl: web -> b')  # fmt: skip
    ws, issues = check_workspace(shop / "workspace.dsl", tmp_path / "cache", lambda: Box(error=error))
    assert ws is None
    assert [(i.rule, i.severity, i.file.name, i.line) for i in issues] == [("C4000", "error", "workspace.dsl", 12)]
    assert issues[0].message == 'The destination element "b" does not exist'


def test_a_workspace_that_reads_is_checked_and_placed(shop, tmp_path):
    ws, issues = check_workspace(shop / "workspace.dsl", tmp_path / "cache", lambda: Box(shop_json(describe_web=False)))
    assert ws.name == "Shop"
    assert {(i.rule, i.line) for i in issues} >= {("C4001", 10), ("C4003", 14)}


def test_the_model_keeps_dsl_identifiers(shop):
    ws = workspace_from_dict(shop_json())
    assert ws.element("3").identifier == "shop.web"
    assert check_module.RULES["C4000"][0] == "error"


# --- the model diff -------------------------------------------------------------------------------------------


def test_the_diff_finds_added_removed_and_changed_parts():
    old = workspace_from_dict(shop_json())
    data = shop_json(rel_description="Browses", extra_system=True)
    data["model"]["softwareSystems"][0]["containers"][0]["name"] = "Storefront"  # renamed: same identifier
    data["model"]["softwareSystems"][0]["containers"].pop(1)  # the database goes
    data["model"]["softwareSystems"][0]["containers"][0]["relationships"] = []
    data["views"]["containerViews"][0]["elements"] = [{"id": "1"}, {"id": "3"}]
    data["views"]["systemContextViews"] = [{"key": "Context", "softwareSystemId": "2", "elements": [{"id": "2"}]}]
    result = diff(old, workspace_from_dict(data))
    found = {(c.kind, c.what, c.name): c.details for c in result.changes}
    assert found[("changed", "element", "container 'Storefront' in Shop")] == ["name: 'Web App' → 'Storefront'"]
    assert ("added", "element", "softwareSystem 'Payments'") in found
    assert ("removed", "element", "container 'Database' in Shop") in found
    assert found[("changed", "relationship", "'Customer' → 'Storefront' 'Browses'")] == [
        "description: nothing → 'Browses'"
    ]
    assert ("removed", "relationship", "'Web App' → 'Database' 'Reads and writes orders'") in found
    assert found[("changed", "view", "container view 'Containers'")] == ["no longer shows container 'Database' in Shop"]
    assert ("added", "view", "systemContext view 'Context'") in found
    assert result.summary == "2 added, 2 removed, 3 changed"
    markdown = result.markdown()
    assert markdown.startswith("### Model changes\n\n2 added, 2 removed, 3 changed.\n")
    assert "- **Changed** container 'Storefront' in Shop\n  - name: 'Web App' → 'Storefront'" in markdown
    assert json.loads(json.dumps(result.to_dict()))["summary"] == result.summary


def test_the_same_model_has_no_changes():
    assert not diff(workspace_from_dict(shop_json()), workspace_from_dict(shop_json()))
    assert diff(workspace_from_dict(shop_json()), workspace_from_dict(shop_json())).summary == "No changes to the model"


def _git(folder: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, check=True).stdout


@pytest.fixture
def repo(tmp_path):
    folder = tmp_path / "repo"
    (folder / "arch").mkdir(parents=True)
    _git(folder, "init", "-q", "-b", "main")
    _git(folder, "config", "user.email", "t@example.com")
    _git(folder, "config", "user.name", "T")
    return folder


def test_a_workspace_json_is_read_as_it_was_at_a_commit(repo, tmp_path):
    file = repo / "arch" / "workspace.json"
    file.write_text(json.dumps(shop_json()), encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "one")
    first = _git(repo, "rev-parse", "HEAD").strip()
    file.write_text(json.dumps(shop_json(extra_system=True)), encoding="utf-8")
    _git(repo, "commit", "-q", "-am", "two")
    then = workspace_at(file, first, tmp_path / "cache")
    now = workspace_at(file, "HEAD", tmp_path / "cache")
    assert diff(then, now).summary == "1 added"
    assert workspace_at(repo / "arch" / "other.json", first, tmp_path / "cache") is None


def test_a_dsl_is_read_at_a_commit_with_what_it_includes_and_kept(repo, tmp_path):
    (repo / "arch" / "workspace.dsl").write_text("workspace {\n  !include model.dsl\n}\n", encoding="utf-8")
    (repo / "arch" / "model.dsl").write_text("model {}\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "one")
    seen = []

    class Seeing(Box):
        def run(self, argv, **kwargs):
            argv_s = [str(a) for a in argv]
            if "-workspace" in argv_s:
                dsl = Path(argv_s[argv_s.index("-workspace") + 1])
                seen.append(sorted(p.name for p in dsl.parent.iterdir()))
            return super().run(argv, **kwargs)

    box = Seeing(shop_json())
    ws = workspace_at(repo / "arch" / "workspace.dsl", "HEAD", tmp_path / "cache", lambda: box)
    assert ws.name == "Shop" and seen and "model.dsl" in seen[0]
    calls = len(box.calls)
    workspace_at(repo / "arch" / "workspace.dsl", "HEAD", tmp_path / "cache", lambda: box)
    assert len(box.calls) == calls  # read once per commit


def test_c4_diff_on_the_command_line(tmp_path, capsys):
    from techwright.c4.cli import run_c4

    (tmp_path / "old").mkdir()
    (tmp_path / "new").mkdir()
    (tmp_path / "old" / "workspace.json").write_text(json.dumps(shop_json()), encoding="utf-8")
    (tmp_path / "new" / "workspace.json").write_text(json.dumps(shop_json(extra_system=True)), encoding="utf-8")
    assert run_c4(["diff", str(tmp_path / "old" / "workspace.json"), str(tmp_path / "new" / "workspace.json"),
                   "--format", "markdown"]) == 0  # fmt: skip
    assert "- **Added** softwareSystem 'Payments'" in capsys.readouterr().out
    assert run_c4(["diff", str(tmp_path / "old" / "workspace.json")]) == 1  # neither a second file nor --from


# --- [[c4:…]] links ---------------------------------------------------------------------------------------------


@pytest.fixture
def project(tmp_path, shop):
    root = shop.parent
    (root / "techwright.yml").write_text("project:\n  name: Shop docs\n", encoding="utf-8")
    (root / "design.md").write_text("# Design\n\nThe [[c4:shop.web|web app]] talks to [[c4:SHOP.DB]].\n\n"
                                    "Not [[c4:shop.wbe]] or [[c4:nothing]].\n", encoding="utf-8")  # fmt: skip
    return root


def test_a_c4_link_names_an_element_and_unknown_ones_are_reported(project):
    links = list(wiki.links((project / "design.md").read_text(encoding="utf-8")))
    assert [link.element for link in links] == ["shop.web", "SHOP.DB", "shop.wbe", "nothing"]
    resolver = wiki.Resolver(project)
    assert resolver.element(links[1]).line == 11  # identifiers ignore case
    problems = resolver.problems((project / "design.md").read_text(encoding="utf-8"), project / "design.md")
    assert problems == [
        (5, "c4", "[[c4:shop.wbe]]: no element has the identifier 'shop.wbe': did you mean [[c4:shop.web]]?"),
        (5, "c4", "[[c4:nothing]]: no element has the identifier 'nothing'"),
    ]


def test_lint_reports_unknown_elements_as_c4005(project):
    from techwright.lint.linter import DocLinter

    issues = [i for i in DocLinter().lint_file(project / "design.md").issues if i.rule == "C4005"]
    assert [(i.line, i.severity) for i in issues] == [(5, "warning"), (5, "warning")]


def test_the_catalogue_anchors_elements_and_a_document_links_to_them(tmp_path):
    from techwright.pandoc.source import link_pages

    ws = workspace_from_dict(shop_json())
    catalogue = generate(ws, "workspace.dsl", levels=["catalogue"])["07_catalogue.md"]
    assert f"[Web App]{{#{anchor('shop.web')}}}" in catalogue and anchor("Shop.Web") == "c4-shop.web"
    page = tmp_path / "page.md"
    page.write_text("See [[c4:shop.web]] and [[c4:other]].\n", encoding="utf-8")
    cat = tmp_path / "07_catalogue.md"
    cat.write_text(catalogue, encoding="utf-8")
    joined = dict(link_pages([(page, page.read_text(encoding="utf-8")), (cat, catalogue)]))
    assert joined[page] == "See [shop.web](#c4-shop.web) and other.\n"  # no catalogue row: plain text
    alone = dict(link_pages([(page, page.read_text(encoding="utf-8"))]))
    assert alone[page] == "See shop.web and other.\n"


def test_the_index_files_element_links_and_lists_mentions(project, tmp_path):
    from techwright.hub.index import Index

    index = Index(project.parent)
    index.refresh()
    mentions = index.mentions(project.name)
    assert sorted(mentions) == ["nothing", "shop.db", "shop.wbe", "shop.web"]
    assert mentions["shop.web"] == [{"path": f"{project.name}/design.md", "line": 3, "link": "[[c4:shop.web|web app]]"}]
    assert list(index.mentions(project.name, ["Shop.Web"])) == ["shop.web"]


def test_an_old_index_is_built_again(tmp_path):
    import sqlite3

    from techwright.hub.index import Index, index_file

    (tmp_path / "p").mkdir()
    (tmp_path / "p" / "a.md").write_text("# A\n\n[[c4:x]]\n", encoding="utf-8")
    Index(tmp_path).refresh()
    db = sqlite3.connect(index_file(tmp_path))
    db.execute("UPDATE links SET target = 'x'")
    db.execute("PRAGMA user_version = 1")
    db.commit()
    db.close()
    again = Index(tmp_path)
    again.refresh()
    assert list(again.mentions("p")) == ["x"]


# --- lint of .dsl files ---------------------------------------------------------------------------------------------


def test_lint_checks_a_dsl_and_the_workspaces_in_a_folder_at_their_lines(project, monkeypatch, tmp_path):
    from techwright.lint import cli as lint_cli

    monkeypatch.setattr(lint_cli, "connect", lambda *a, **k: Box(shop_json(describe_web=False)))
    report = tmp_path / "lint.json"
    lint_cli.run([str(project / "shop" / "workspace.dsl"), "--format", "json", "--output", str(report)])
    issues = json.loads(report.read_text(encoding="utf-8"))["issues"]
    assert {(Path(i["file"]).name, i["line"], i["rule"]) for i in issues} >= {("workspace.dsl", 10, "C4001"),
                                                                              ("workspace.dsl", 14, "C4003")}  # fmt: skip
    report.unlink()
    lint_cli.run([str(project), "--format", "json", "--output", str(report)])
    rules = {i["rule"] for i in json.loads(report.read_text(encoding="utf-8"))["issues"]}
    assert {"C4001", "C4005"} <= rules  # the model, and the page's links to it


# --- the diagrams preview -----------------------------------------------------------------------------------------


def test_the_preview_draws_every_view_with_a_picker(shop, tmp_path):
    from techwright.c4.preview import build

    made = {}

    def convert(page: Path, html: Path) -> Path:
        made["markdown"] = page.read_text(encoding="utf-8")
        html.write_text("<html><body><p>views</p></body></html>", encoding="utf-8")
        return html

    out = build(shop / "people.dsl", tmp_path / "p.html", lambda: Box(shop_json()), convert)  # an included part
    assert '::: {.c4-view data-key="Containers" data-title="Containers (container)"}' in made["markdown"]
    assert "```plantuml\n@startuml\nA -> B\n@enduml\n```" in made["markdown"]
    assert "c4-bar" in out.read_text(encoding="utf-8")


def test_a_preview_of_a_broken_model_names_its_line(shop, tmp_path):
    from techwright.c4.preview import build
    from techwright.errors import ConversionError

    error = "StructurizrDslParserException: Unexpected tokens at line 3 of /x/shop/workspace.dsl: oops"
    with pytest.raises(ConversionError, match=r"workspace.dsl line 3: Unexpected tokens"):
        build(shop / "workspace.dsl", tmp_path / "p.html", lambda: Box(error=error), lambda p, h: h)


def test_a_model_preview_is_built_again_only_for_its_own_files(tmp_path, shop):
    from techwright.web.preview import Preview, PreviewManager

    manager = PreviewManager(command=["x"])
    scheduled = []
    manager.schedule = scheduled.append
    preview = Preview("k", shop / "workspace.dsl", shop.parent, "c4", tmp_path / "o.html")
    manager.previews["k"] = preview
    manager.changed(shop.parent / "design.md")
    manager.changed(shop.parent / "elsewhere" / "x.dsl")
    assert scheduled == []
    manager.changed(shop / "people.dsl")
    manager.changed(shop / "workspace.json")
    assert scheduled == [preview, preview]


# --- techwright web ---------------------------------------------------------------------------------------------------

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from techwright.web.app import Settings, create_app  # noqa: E402
from techwright.web.arrange import Arranger, Session, rewrite  # noqa: E402
from techwright.web.jobs import JobManager  # noqa: E402


class FakeArranger:
    def __init__(self):
        self.sessions = {}
        self.forwarded = []

    def start(self, file, user):
        session = Session("tok3n", Path(file).resolve(), user, "http://local", None, Path(file).name == "workspace.dsl")
        self.sessions[session.key] = session
        return session

    def get(self, key):
        return self.sessions.get(key)

    def of_file(self, file):
        return next((s for s in self.sessions.values() if s.file == Path(file).resolve()), None)

    def stop(self, key):
        return self.sessions.pop(key, None) is not None

    def forward(self, session, method, path, query, headers, body):
        self.forwarded.append((method, path, query, body, headers))
        return 200, {"Content-Type": "text/html", "Content-Security-Policy": "script-src 'nonce-x'"}, b"<p>Local</p>"

    def run(self, stop):
        stop.wait()

    def close(self):
        pass


@pytest.fixture
def web(project):
    arranger = FakeArranger()
    client = TestClient(create_app(Settings(root=project.parent, git_loop=False, arranger=arranger), JobManager(1)))
    client.app.state.index.refresh()
    return client, arranger, project.name


def test_the_elements_of_a_workspace_with_the_pages_that_mention_them(web):
    client, _, name = web
    with client:
        found = client.get("/api/c4/elements", params={"path": f"{name}/shop/workspace.dsl"}).json()["elements"]
    web_app = next(e for e in found if e["identifier"] == "shop.web")
    assert web_app["line"] == 10 and web_app["path"] == f"{name}/shop/workspace.dsl"
    assert [m["path"] for m in web_app["mentions"]] == [f"{name}/design.md"]
    admin = next(e for e in found if e["identifier"] == "admin")
    assert admin["path"] == f"{name}/shop/people.dsl" and admin["mentions"] == []


def test_following_a_c4_link_opens_the_definition(web):
    client, _, name = web
    with client:
        found = client.get("/api/resolve", params={"source": f"{name}/design.md", "link": "c4:shop.db"}).json()
        assert found == {"pages": [f"{name}/shop/workspace.dsl"], "heading": None, "line": 11, "element": True}
        assert client.get("/api/resolve", params={"source": f"{name}/design.md", "link": "c4:nope"}).status_code == 404


def test_a_dsl_has_the_diagrams_preview_and_only_it(web, monkeypatch):
    client, _, name = web
    monkeypatch.setattr(client.app.state.previews, "schedule", lambda preview: None)
    with client:
        assert client.post("/api/preview", json={"path": f"{name}/shop/workspace.dsl", "kind": "c4"}).status_code == 200
        assert (
            client.post("/api/preview", json={"path": f"{name}/shop/workspace.dsl", "kind": "document"}).status_code
            == 400
        )
        assert client.post("/api/preview", json={"path": f"{name}/design.md", "kind": "c4"}).status_code == 400


def test_arranging_starts_local_and_shows_it_under_the_server_in_a_sandbox(web):
    client, arranger, name = web
    with client:
        started = client.post("/api/c4/arrange", json={"path": f"{name}/shop/workspace.dsl"}).json()
        assert started["url"] == "/c4/tok3n/workspace/1/diagrams" and started["kept"] is True
        assert client.get("/api/c4/arrange", params={"path": f"{name}/shop/workspace.dsl"}).json()["key"] == "tok3n"
        client.cookies.clear()  # Local's pages carry no sign-in: the token alone lets them through
        page = client.get("/c4/tok3n/workspace/1/diagrams?x=1")
        assert page.status_code == 200 and page.text == "<p>Local</p>"
        assert (
            page.headers["content-security-policy"]
            == "script-src 'nonce-x'; sandbox allow-scripts allow-forms allow-popups allow-modals allow-downloads"
        )
        assert arranger.forwarded[-1][:3] == ("GET", "workspace/1/diagrams", "x=1")
        put = client.put("/c4/tok3n/api/workspace/1", content=b'{"views": {}}')
        assert put.status_code == 200 and arranger.forwarded[-1][3] == b'{"views": {}}'
        assert client.options("/c4/tok3n/api/workspace/1").status_code == 204
        assert client.get("/c4/wrong/workspace/1/diagrams").status_code == 404
        assert client.delete("/api/c4/arrange", params={"path": f"{name}/shop/workspace.dsl"}).json() == {
            "stopped": True
        }
        assert client.get("/c4/tok3n/workspace/1/diagrams").status_code == 404


def test_only_a_workspace_can_be_arranged(web):
    client, _, name = web
    with client:
        assert client.post("/api/c4/arrange", json={"path": f"{name}/design.md"}).status_code == 400


def test_locals_addresses_are_moved_under_the_session():
    page = ('<link href="/static/css/a.css"><script src="/c4/k/static/js/b.js"></script><a href="/">x</a>'
            "<script>var u='/workspace/1'; new Client(\"/api\", \"1\"); x.css('background: url(/static/img/c.png)')</script>")  # fmt: skip
    assert rewrite(page, "/c4/k") == (
        '<link href="/c4/k/static/css/a.css"><script src="/c4/k/static/js/b.js"></script>'
        '<a href="/c4/k/workspace/1/diagrams">x</a>'
        "<script>var u='/c4/k/workspace/1'; new Client(\"/c4/k/api\", \"1\"); x.css('background: url(/c4/k/static/img/c.png)')</script>"
    )
    # Local's API client adds its paths to the address it was given, which already has the base
    script = "var url = this.#apiUrl + \"/workspace/\" + id; if (this.#apiUrl === '/api') {}"
    assert (
        rewrite(script, "/c4/k")
        == "var url = this.#apiUrl + \"/workspace/\" + id; if (this.#apiUrl === '/c4/k/api') {}"
    )


def test_locals_pages_get_stand_ins_for_cookies_and_storage_under_their_nonce():
    from techwright.web.arrange import shimmed

    page = '<html><head><title>x</title><script nonce="abc">go()</script></head></html>'
    done = shimmed(page)
    assert done.startswith('<html><head><script nonce="abc">(function () {')
    assert (
        "localStorage" in done
        and 'document, "cookie"' in done
        and done.endswith('<title>x</title><script nonce="abc">go()</script></head></html>')
    )
    assert shimmed("<html><head></head></html>").startswith("<html><head><script>(function")


class FakeStack:
    started: list = []

    def __init__(self, runtime, file, **options):
        self.file, self.options, self.down_called = file, options, False

    def up(self):
        FakeStack.started.append(self)
        return True

    def down(self):
        self.down_called = True


class Engine:
    def engine(self, args, **kwargs):
        return ToolResult(1, "", "")


def test_the_arranger_runs_one_local_per_workspace_records_layouts_and_stops_idle_ones(shop, monkeypatch):
    FakeStack.started = []
    saved = []
    arranger = Arranger(
        lambda: Engine(), lambda file, user: saved.append((file.name, user)), stack_class=FakeStack, idle=60
    )
    first = arranger.start(shop / "workspace.dsl", "alice")
    again = arranger.start(shop / "workspace.dsl", "bob")  # joins it, and now arranges for bob
    assert first is again and len(FakeStack.started) == 1 and first.user == "bob"
    options = FakeStack.started[0].options
    assert options["live"] is True and options["name"].startswith("techwright-c4-") and options["port"]
    assert len(first.key) >= 32  # a random token, not a hash of the path
    (shop / "workspace.json").write_text("{}", encoding="utf-8")
    arranger.sweep()
    assert saved == [("workspace.json", "bob")]
    arranger.sweep()
    assert len(saved) == 1  # once per save
    first.used = time.monotonic() - 120
    arranger.sweep()
    assert arranger.of_file(shop / "workspace.dsl") is None and FakeStack.started[0].down_called


def test_two_people_starting_one_workspace_at_once_share_one_local(shop):
    FakeStack.started = []
    gate = threading.Event()

    class Slow(FakeStack):
        def up(self):
            gate.wait(5)
            return super().up()

    arranger = Arranger(lambda: Engine(), lambda *a: None, stack_class=Slow)
    found = []
    threads = [
        threading.Thread(target=lambda u=u: found.append(arranger.start(shop / "workspace.dsl", u))) for u in "ab"
    ]
    for thread in threads:
        thread.start()
    time.sleep(0.2)
    gate.set()
    for thread in threads:
        thread.join(5)
    assert len(FakeStack.started) == 1 and found[0] is found[1]
