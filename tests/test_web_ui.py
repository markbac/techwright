"""techwright web, the redesign (#264): what the status bar, the Changes tab, the tree's chips, a project's home page
and the help pane read from the server."""

from __future__ import annotations

import datetime
import subprocess

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("multipart")

from fastapi.testclient import TestClient  # noqa: E402

from techwright.web import samples  # noqa: E402
from techwright.web.app import Settings, create_app  # noqa: E402
from techwright.web.jobs import JobManager  # noqa: E402


def run(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def root(tmp_path):
    workspace = tmp_path / "ws"
    (workspace / "demo" / "design").mkdir(parents=True)
    (workspace / "demo" / "guide.md").write_text(
        "---\nstatus: Approved\nversion: 1.2.0\n---\n# Guide\n\nHello.\n", encoding="utf-8"
    )
    (workspace / "demo" / "design" / "arch.md").write_text(
        "---\nstatus: Draft\nreview_due: 2020-01-31\n---\n# Architecture\n\n- [ ] Draw it due:2020-02-01\n",
        encoding="utf-8",
    )
    (workspace / "demo" / "techwright.yml").write_text(
        "spaces:\n  design:\n    path: design\n    blueprint: diataxis\n", encoding="utf-8"
    )
    return workspace


def server(root):
    client = TestClient(create_app(Settings(root=root, git_loop=False), JobManager(1, timeout=60)))
    client.app.state.index.refresh()  # the server indexes in the background; a test does it now
    return client


def test_git_status_gives_the_edited_files_and_recent_commits(root):
    with server(root) as client:
        client.post("/api/commit", json={"path": "demo", "message": "First"})
        (root / "demo" / "guide.md").write_text("# Guide\n\nChanged.\n", encoding="utf-8")
        (root / "demo" / "new.md").write_text("# New\n", encoding="utf-8")
        status = client.get("/api/git", params={"project": "demo"}).json()
        edited = {f["path"]: f["state"] for f in status["edited"]}
        assert edited == {"demo/guide.md": "modified", "demo/new.md": "added"}
        assert status["recent"][0]["message"] == "First" and status["ahead"] == 0 and status["upstream"] is None
        assert client.get("/api/projects").json()[0]["branch"] == "main"


def test_sync_sends_the_commits_to_the_remote_and_says_how_far_it_is(root, tmp_path):
    remote = tmp_path / "remote.git"
    run("init", "-q", "--bare", "-b", "main", str(remote), cwd=tmp_path)
    with server(root) as client:
        assert client.post("/api/sync", json={"path": "demo"}).status_code == 400  # no history yet
        client.post("/api/commit", json={"path": "demo", "message": "First"})
        assert client.post("/api/sync", json={"path": "demo"}).json() == {"state": "no remote", "pushed": False}
        run("remote", "add", "origin", str(remote), cwd=root / "demo")
        run("push", "-q", "-u", "origin", "main", cwd=root / "demo")
        # A commit through the page is pushed at once; one made by other means waits for Sync
        run(
            "-c",
            "user.name=T",
            "-c",
            "user.email=t@example.com",
            "commit",
            "-q",
            "--allow-empty",
            "-m",
            "Second",
            cwd=root / "demo",
        )
        assert client.get("/api/git", params={"project": "demo"}).json()["ahead"] == 1
        done = client.post("/api/sync", json={"path": "demo"}).json()
        assert done["pushed"] and done["state"] == "up to date"
        status = client.get("/api/git", params={"project": "demo"}).json()
        assert status["ahead"] == 0 and status["behind"] == 0 and status["upstream"] == "origin/main"
        assert client.get("/api/projects").json()[0]["remote"] is True


def test_pages_give_their_status_and_version_for_the_tree(root):
    with server(root) as client:
        pages = {p["path"]: p for p in client.get("/api/pages").json()}
        assert pages["demo/guide.md"]["status"] == "Approved" and pages["demo/guide.md"]["version"] == "1.2.0"
        assert pages["demo/design/arch.md"]["status"] == "Draft" and "version" not in pages["demo/design/arch.md"]


def test_a_projects_overview_has_its_spaces_overdue_reviews_and_tasks(root):
    with server(root) as client:
        found = client.get("/api/overview", params={"project": "demo"}).json()
        spaces = {s["folder"]: s for s in found["spaces"]}
        assert spaces["demo/design"]["blueprint"]["name"] == "diataxis" and spaces["demo"]["blueprint"] is None
        assert spaces["demo/design"]["statuses"] == {"draft": 1} and spaces["demo"]["pages"] == 2
        assert [p["path"] for p in found["overdue"]] == ["demo/design/arch.md"]
        assert [t["text"] for t in found["tasks"]] and found["tasks"][0]["due"] < datetime.date.today().isoformat()


def test_help_serves_the_user_guide_as_html(root):
    if samples.source_root() is None:
        pytest.skip("techwright was installed without its documentation")
    with server(root) as client:
        contents = client.get("/api/help").json()
        assert contents["available"]
        names = {p["name"] for p in contents["pages"]}
        assert "how-to/start-a-change" in names and {p["section"] for p in contents["pages"]} >= {
            "Tutorials",
            "Reference",
        }
        page = client.get("/api/help/page", params={"name": "how-to/start-a-change"}).json()
        assert page["title"] == "Start and finish a change" and "<h1>" in page["html"] and "status:" not in page["html"]
        assert client.get("/api/help/page", params={"name": "../../secrets"}).status_code == 404
        assert client.get("/api/help/page", params={"name": "how-to/nothing"}).status_code == 404


def test_the_page_has_the_redesigns_parts():
    from pathlib import Path

    static = Path(__file__).resolve().parents[1] / "src" / "techwright" / "web" / "static"
    page = (static / "index.html").read_text(encoding="utf-8")
    for part in (
        'id="find-anything"',
        'id="help-button"',
        '<meta name="nt-app-help" content="#help-button">',
        '<template id="nt-about-more">',
        'id="status-bar"',
        'data-group="changes"',
        'data-body="help"',
        "ui.js",
        'id="reading-toggle"',
        'id="reading-back"',
        'id="write-bar"',
        'data-view="find"',
        'id="more-button"',
    ):
        assert part in page
    # the colours, light/dark and About come from the Neutralino UI kit (static/nt/), as a "tool" (Lavender)
    assert "--accent: var(--nt-accent)" in (static / "app.css").read_text(encoding="utf-8")
    assert "data-nt-appearance" in page and "data-nt-about" in page and 'class="nt-brand-app">techwright<' in page
    assert (static / "nt" / "nt.css").is_file() and (static / "nt" / "nt.js").is_file()
    logo = (static / "logo.svg").read_text(encoding="utf-8")
    assert logo.startswith("<svg") and "#4f46e5" in logo
    for name in ("index.html", "login.html", "library.html", "capture.html"):  # the logo, and as the tab's icon
        html = (static / name).read_text(encoding="utf-8")
        assert 'href="/static/logo.svg"' in html and 'class="logo" src="/static/logo.svg"' in html
        assert 'data-app-type="tool"' in html and '<script src="/static/nt/nt.js"></script>' in html
        assert html.index("/static/nt/nt.css") < html.index("/static/app.css")  # the app's rules come after the kit's


def test_deleting_a_whole_project_succeeds_and_forgets_its_pages(root):
    with server(root) as client:
        client.post("/api/commit", json={"path": "demo", "message": "First"})
        assert any(p["path"].startswith("demo/") for p in client.get("/api/pages").json())
        done = client.delete("/api/path", params={"path": "demo"})
        assert done.status_code == 200, done.text  # it was a 404, after the folder had gone
        assert not (root / "demo").exists()
        assert client.get("/api/projects").json() == []
        assert client.get("/api/pages").json() == []


def test_a_preview_sends_its_links_and_pictures_to_the_page(root, monkeypatch):
    # The preview is sandboxed: a link to another page, or a picture to enlarge, is sent to the page by message
    from techwright.web import app as web_app

    assert "techwrightLink" in web_app.LINKS and "techwrightZoom" in web_app.ZOOM
    assert "[#&]a=" in web_app.SCROLL  # a link to a heading opens the page there
    output = root / "built.html"
    output.write_text("<html><body><p><a href='other.md'>Other</a></p></body></html>", encoding="utf-8")

    class Built:
        def __init__(self, kind):
            self.kind, self.output, self.source = kind, output, root / "demo" / "page.md"

    with server(root) as client:
        previews = client.app.state.previews
        for kind, zoom in (("document", True), ("poster", True), ("deck", False), ("c4", False)):
            monkeypatch.setattr(previews, "get", lambda _id, kind=kind: Built(kind))
            page = client.get("/preview/any").text
            assert ("techwrightZoom" in page) is zoom, kind
            assert ("techwrightLink" in page) is (kind != "c4"), kind


def test_a_page_is_linted_as_it_is_typed(root):
    # The text in the editor, which may not be saved yet, is checked with techwright's own rules
    with server(root) as client:
        text = "# Guide\n\nWe do this in order to help.\n\n### Too deep\n\nSee [[no such page]].\n"
        found = client.post("/api/lint/text", json={"path": "demo/guide.md", "text": text})
        assert found.status_code == 200, found.text
        issues = {(i["line"], i["rule"]) for i in found.json()["issues"]}
        assert {(3, "DOC002"), (5, "DOC005"), (7, "DOC006")} <= issues
        assert (root / "demo" / "guide.md").read_text(encoding="utf-8").startswith("---")  # the file is not touched
        clean = client.post("/api/lint/text", json={"path": "demo/guide.md", "text": "# Guide\n\nShort and plain.\n"})
        assert clean.json()["issues"] == []
        assert client.post("/api/lint/text", json={"path": "demo/notes.txt", "text": "x"}).status_code == 400
        assert client.post("/api/lint/text", json={"path": "../outside.md", "text": "x"}).status_code == 400


def test_source_word_and_pdf_files_each_open_in_their_own_view(root):
    client = TestClient(create_app(Settings(root=root, git_loop=False), JobManager(1, timeout=60)))
    # Any file but a known binary one opens in the editor; the server says when one is not text after all
    (root / "demo" / "meter.c").write_text("int main(void) { return 0; }\n", encoding="utf-8")
    assert client.get("/api/file", params={"path": "demo/meter.c"}).json()["text"].startswith("int main")
    (root / "demo" / "blob.dat").write_bytes(b"\x00\x01binary")
    assert client.get("/api/file", params={"path": "demo/blob.dat"}).status_code == 415
    page = client.get("/static/app.js").text
    assert "const BINARY" in page and "isPdf(path)" in page and "isWord(path)" in page
    viewer = client.get("/static/docx.js")  # the Word viewer, a bundle of its own loaded when a .docx is opened
    assert viewer.status_code == 200 and "techwrightDocx" in viewer.text


def test_info_gives_the_versions_date_for_about(root):
    with server(root) as client:
        date = client.get("/api/info").json()["version_date"]
    assert datetime.date.fromisoformat(date) <= datetime.date.today()
