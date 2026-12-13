"""techwright web's wiki: search, the page list, backlinks, new pages from links, renames, tasks, daily and inbox."""

from __future__ import annotations

import datetime

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("multipart")

from fastapi.testclient import TestClient  # noqa: E402

from techwright.hub.cli import run_hub  # noqa: E402
from techwright.hub.store import Store  # noqa: E402
from techwright.web.app import Settings, create_app  # noqa: E402
from techwright.web.jobs import JobManager  # noqa: E402
from techwright.web.people import hub_file  # noqa: E402

PASSWORD = "correct horse"


@pytest.fixture
def root(tmp_path):
    workspace = tmp_path / "ws"
    demo = workspace / "demo"
    demo.mkdir(parents=True)
    (demo / "install.md").write_text("---\ntitle: Install guide\n---\n# Install\n\n## Windows\n\nUse the MSI package.\n\n"
                                     "- [ ] Sign the MSI due:2027-01-10\n", encoding="utf-8")  # fmt: skip
    (demo / "home.md").write_text(
        "# Home\n\nStart with [[Install guide]], then [[install#Windows|Windows]].\n", encoding="utf-8"
    )
    (workspace / "secret").mkdir()
    (workspace / "secret" / "plan.md").write_text("# Plan\n\nThe MSI is late.\n", encoding="utf-8")
    return workspace


def server(root, **settings):
    client = TestClient(create_app(Settings(root=root, git_loop=False, **settings), JobManager(1)))
    client.app.state.index.refresh()
    return client


def test_search_finds_sections_of_the_pages_you_can_see(root):
    store = Store(hub_file(root))
    store.add_user("alice", "Alice", "a@example.com", password=PASSWORD, admin=True)
    bob = store.add_user("bob", "Bob", "b@example.com", password=PASSWORD)
    store.grant("demo", bob.id, "reader")
    with server(root, default_role="none") as client:
        client.post("/auth/login", json={"login": "bob", "password": PASSWORD})
        hits = client.get("/api/search", params={"q": "msi"}).json()
        assert [(h["path"], h["heading"]) for h in hits] == [("demo/install.md", "Install > Windows")]  # not secret/
        assert [p["path"] for p in client.get("/api/pages").json()] == ["demo/home.md", "demo/install.md"]


def test_backlinks_and_resolving_a_link(root):
    with server(root) as client:
        back = client.get("/api/backlinks", params={"path": "demo/install.md"}).json()
        assert {b["link"] for b in back} == {"[[Install guide]]", "[[install#Windows|Windows]]"}
        assert client.get("/api/resolve", params={"source": "demo/home.md", "link": "Install guide"}).json() == {
            "pages": ["demo/install.md"], "heading": None}  # fmt: skip
        assert client.get("/api/resolve", params={"source": "demo/home.md", "link": "Nowhere"}).json()["pages"] == []


def test_a_link_to_a_missing_page_makes_the_page(root):
    with server(root) as client:
        made = client.post("/api/pages/new", json={"source": "demo/home.md", "link": "Release notes"}).json()
        assert made == {"path": "demo/release-notes.md"}
        assert (root / "demo" / "release-notes.md").read_text(encoding="utf-8") == "# Release notes\n\n"
        again = client.post("/api/pages/new", json={"source": "demo/home.md", "link": "Release notes"})
        assert again.status_code == 409
        assert client.post("/api/pages/new", json={"source": "demo/home.md", "link": "PAGEBREAK"}).status_code == 400


def test_a_rename_updates_the_links_that_no_longer_find_the_page(root):
    with server(root) as client:
        done = client.post("/api/rename", json={"path": "demo/install.md", "to": "demo/setup.md"}).json()
        assert done == {"path": "demo/setup.md", "updated": ["demo/home.md"]}
        home = (root / "demo" / "home.md").read_text(encoding="utf-8")
        # by title it still finds it; by file name it is renamed, keeping its heading and text
        assert home == "# Home\n\nStart with [[Install guide]], then [[setup#Windows|Windows]].\n"
        assert [b["path"] for b in client.get("/api/backlinks", params={"path": "demo/setup.md"}).json()] == [
            "demo/home.md", "demo/home.md"]  # fmt: skip


def test_tasks_across_a_project(root):
    with server(root) as client:
        tasks = client.get("/api/tasks", params={"project": "demo"}).json()
        assert [(t["path"], t["text"], t["due"]) for t in tasks] == [
            ("demo/install.md", "Sign the MSI due:2027-01-10", "2027-01-10")]  # fmt: skip
        client.put("/api/file", json={"path": "demo/home.md", "text": "# Home\n\n- [ ] Write the intro\n"})
        assert len(client.get("/api/tasks", params={"project": "demo"}).json()) == 2  # indexed on save


def test_the_daily_page_and_the_inbox_are_in_your_personal_space(root):
    store = Store(hub_file(root))
    store.add_user("alice", "Alice", "a@example.com", password=PASSWORD, admin=True)
    store.add_user("bob", "Bob", "b@example.com", password=PASSWORD)
    with server(root) as client:
        client.post("/auth/login", json={"login": "bob", "password": PASSWORD})
        today = client.post("/api/daily").json()["path"]
        assert today == f"@bob/daily/{datetime.date.today().isoformat()}.md"
        assert "## Tasks" in (root / today).read_text(encoding="utf-8")
        (root / today).write_text("# Mine\n", encoding="utf-8")
        assert client.post("/api/daily").json()["path"] == today and (root / today).read_text() == "# Mine\n"
        assert client.post("/api/capture", json={"text": "  Call   the supplier "}).json() == {"path": "@bob/inbox.md"}
        client.post("/api/capture", json={"text": "Order cables"})
        inbox = (root / "@bob" / "inbox.md").read_text(encoding="utf-8")
        assert inbox.startswith("# Inbox") and "- [ ] Call the supplier (" in inbox and "- [ ] Order cables (" in inbox
        assert client.post("/api/capture", json={"text": "  "}).status_code == 400
    with server(root) as client:
        client.post("/auth/login", json={"login": "alice", "password": PASSWORD})
        assert client.get("/api/file", params={"path": "@bob/inbox.md"}).is_success  # alice is an admin
        client.post("/auth/logout")


def test_the_index_is_rebuilt_from_the_command_line(root, capsys):
    assert run_hub(["index", "--root", str(root)]) == 0
    assert "indexed   3 page(s)" in capsys.readouterr().out
    assert run_hub(["index", "--root", str(root)]) == 0
    assert "indexed   0 page(s)" in capsys.readouterr().out
    assert run_hub(["index", "--root", str(root), "--rebuild"]) == 0
    assert "indexed   3 page(s)" in capsys.readouterr().out


@pytest.mark.parametrize("path", ["/", "/capture", "/library"])
def test_a_page_sends_someone_signed_out_to_sign_in(root, path):
    Store(hub_file(root)).add_user("alice", "Alice", "a@example.com", password=PASSWORD, admin=True)
    with server(root) as client:
        page = client.get(path, follow_redirects=False)
        assert page.status_code == 303 and page.headers["location"] == "/login"
        assert client.get("/api/library").status_code == 401  # the API is not a page


def test_the_capture_page_can_be_added_to_a_home_screen(root):
    store = Store(hub_file(root))
    store.add_user("alice", "Alice", "a@example.com", password=PASSWORD, admin=True)
    with server(root) as client:
        page = client.get("/capture", follow_redirects=False)
        assert page.status_code == 303 and page.headers["location"] == "/login"  # sign in first
        client.post("/auth/login", json={"login": "alice", "password": PASSWORD})
        assert 'rel="manifest"' in client.get("/capture").text
        manifest = client.get("/static/manifest.json").json()
        assert manifest["start_url"] == "/capture" and manifest["display"] == "standalone"
        assert {icon["sizes"] for icon in manifest["icons"]} == {"192x192", "512x512"}
        assert client.get("/static/icon-512.png").content[:4] == b"\x89PNG"


def test_a_blueprint_gives_new_pages_of_a_type_and_an_archive_that_keeps_links(root):
    with server(root) as client:
        assert client.get("/api/blueprint", params={"path": "demo/home.md"}).json() == {}
        assert [b["name"] for b in client.get("/api/blueprints").json()] == [
            "arc42",
            "diataxis",
            "johnny-decimal",
            "para",
            "requirements",
        ]
        used = client.post("/api/blueprint/use", json={"path": "demo", "blueprint": "para"}).json()
        assert "demo/techwright.yml" in used["written"] and "demo/index.md" in used["written"]
        assert client.post("/api/blueprint/use", json={"path": "demo", "blueprint": "para"}).status_code == 409
        info = client.get("/api/blueprint", params={"path": "demo/home.md"}).json()
        assert (info["name"], info["space"], info["archive"]) == ("para", "demo", "demo/archive")
        assert [t["name"] for t in info["types"]] == ["project", "area", "resource"]

        made = client.post("/api/pages/typed", json={"path": "demo", "type": "project", "title": "New pump"}).json()
        assert made == {"path": "demo/projects/new-pump.md"}
        assert "type: project\nstatus: active" in (root / "demo" / "projects" / "new-pump.md").read_text()
        again = client.post("/api/pages/typed", json={"path": "demo", "type": "project", "title": "New pump"})
        assert again.status_code == 409

        client.put(
            "/api/file", json={"path": "demo/home.md", "text": "# Home\n\nSee [[new-pump]], [[projects/new-pump]].\n"}
        )
        done = client.post("/api/archive", json={"path": "demo/projects"}).json()
        assert done == {"path": "demo/archive/projects", "updated": ["demo/home.md"]}
        # by file name it still finds it; by its old path it no longer would, so that one is written anew
        assert (root / "demo" / "home.md").read_text() == "# Home\n\nSee [[new-pump]], [[new-pump]].\n"
        assert (root / "demo" / "archive" / "projects" / "new-pump.md").is_file()
        (root / "demo" / "projects").mkdir()
        (root / "demo" / "projects" / "new-pump.md").write_text("# Another\n", encoding="utf-8")
        client.app.state.index.refresh()
        moved = client.post("/api/archive", json={"path": "demo/archive/projects/new-pump.md"})
        assert moved.status_code == 400  # already in the archive
