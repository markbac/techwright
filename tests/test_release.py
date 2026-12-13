"""Frozen releases, the library, and spaces in a source repository."""

from __future__ import annotations

import base64
import json
import subprocess
from pathlib import Path

import pytest

from techwright import approval, freeze
from techwright.approve_cli import run_release
from techwright.config import ConfigError, load_config, release_formats_of
from techwright.hub import reviewing, source
from techwright.hub.github import GitHubApp
from techwright.hub.notify import Notifier
from techwright.hub.releasing import publish
from techwright.hub.saving import Saver
from techwright.hub.store import Store

PAGE = """---
title: Pump
document_number: SN-PR-001
status: Draft
owner: alice
---

# Pump

## Install

Bolt it down.
"""


def run(*args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def fake_render(kind, source_path, output):
    """Stands in for a build: the output holds the kind and the page's text as it was at the tag."""
    output.write_bytes(f"{kind}\n{source_path.read_text(encoding='utf-8')}".encode())


@pytest.fixture
def repo(tmp_path):
    folder = tmp_path / "repo"
    (folder / "docs").mkdir(parents=True)
    run("init", "-q", "-b", "main", cwd=folder)
    run("config", "user.name", "Alice", cwd=folder)
    run("config", "user.email", "alice@example.com", cwd=folder)
    (folder / "docs" / "pump.md").write_text(PAGE, encoding="utf-8")
    run("add", "-A", cwd=folder)
    run("commit", "-q", "-m", "Start", cwd=folder)
    approval.approve(approval.plan(folder / "docs" / "pump.md"), "Alice", "alice@example.com")
    return folder


# --- freezing --------------------------------------------------------------------------------------


def test_a_release_is_built_from_its_tag_once_with_checksums(repo):
    page = repo / "docs" / "pump.md"
    page.write_text(page.read_text(encoding="utf-8") + "\nA draft line after the release.\n", encoding="utf-8")
    done = freeze.freeze(repo, "SN-PR-001", render=fake_render)
    folder = repo / "releases" / "SN-PR-001" / "1.0.0"
    assert done.folder == folder and [f["name"] for f in done.files] == [
        "SN-PR-001-v1.0.0.docx",
        "SN-PR-001-v1.0.0.pdf",
    ]
    built = (folder / "SN-PR-001-v1.0.0.pdf").read_text(encoding="utf-8")
    assert built.startswith("pdf\n") and "draft line" not in built  # as it was at the tag
    sums = (folder / freeze.SUMS).read_text(encoding="utf-8").splitlines()
    assert sums[0] == f"{freeze.sha256(folder / 'SN-PR-001-v1.0.0.docx')}  SN-PR-001-v1.0.0.docx"
    record = json.loads((folder / freeze.RECORD).read_text(encoding="utf-8"))
    assert (record["tag"], record["approver"], record["path"]) == (
        "SN-PR-001/v1.0.0",
        "Alice <alice@example.com>",
        "docs/pump.md",
    )
    assert freeze.verify(folder) == []
    with pytest.raises(freeze.FreezeError, match="frozen already"):
        freeze.freeze(repo, "SN-PR-001", render=fake_render)
    (folder / "SN-PR-001-v1.0.0.pdf").write_text("changed", encoding="utf-8")
    assert freeze.verify(folder) == ["SN-PR-001-v1.0.0.pdf has changed since it was frozen"]
    assert "tree" not in run("worktree", "list", cwd=repo)  # the scratch worktree is gone
    with pytest.raises(freeze.FreezeError, match="no version 9.9.9"):
        freeze.freeze(repo, "SN-PR-001", "9.9.9", render=fake_render)


def test_the_pages_a_release_includes_are_generated_in_its_tree_first(tmp_path):
    # An arc42 book includes generated pages, which are not in Git: freezing writes them from the tag.
    folder = tmp_path / "repo"
    (folder / "docs").mkdir(parents=True)
    run("init", "-q", "-b", "main", cwd=folder)
    (folder / ".gitignore").write_text("docs/generated/\n", encoding="utf-8")
    (folder / "techwright.yml").write_text(
        "content:\n  generators:\n    - {type: glossary, output: docs/generated/terms.md, source: docs/terms.yml}\n",
        encoding="utf-8",
    )
    (folder / "docs" / "terms.yml").write_text("Pump: It moves water.\n", encoding="utf-8")
    (folder / "docs" / "book.md").write_text(PAGE + "\n[[INCLUDE: generated/terms.md]]\n", encoding="utf-8")
    run("add", "-A", cwd=folder)
    run("-c", "user.name=A", "-c", "user.email=a@x", "commit", "-q", "-m", "Start", cwd=folder)
    approval.approve(approval.plan(folder / "docs" / "book.md"), "Alice", "alice@example.com")
    seen = []

    def render(kind, source_path, output):
        seen.append((source_path.parent / "generated" / "terms.md").read_text(encoding="utf-8"))
        fake_render(kind, source_path, output)

    freeze.freeze(folder, "SN-PR-001", formats=["pdf"], render=render)
    assert "It moves water." in seen[0]
    assert not (folder / "docs" / "generated").exists()  # written in the release's own tree, not the clone


def test_the_formats_come_from_the_page_then_techwright_yml(tmp_path):
    page = tmp_path / "p.md"
    page.write_text("---\nrelease_formats: [html, pdf]\n---\n# P\n", encoding="utf-8")
    assert freeze.formats_for(page, ["docx"]) == ["html", "pdf"]
    page.write_text("# P\n", encoding="utf-8")
    assert freeze.formats_for(page, ["docx"]) == ["docx"] and freeze.formats_for(page) == ["docx", "pdf"]
    page.write_text("---\nrelease_formats: epub\n---\n", encoding="utf-8")
    with pytest.raises(freeze.FreezeError, match="epub"):
        freeze.formats_for(page)

    (tmp_path / "design" / "adr").mkdir(parents=True)
    (tmp_path / "techwright.yml").write_text(
        "release_formats: [pdf]\nspaces:\n  design:\n    path: design\n    release_formats: [html]\n", encoding="utf-8"
    )
    config = load_config(tmp_path / "techwright.yml")
    assert release_formats_of(config, tmp_path / "design" / "adr" / "a.md") == ["html"]
    assert release_formats_of(config, tmp_path / "other.md") == ["pdf"]
    (tmp_path / "techwright.yml").write_text("release_formats: [rtf]\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="release_formats"):
        load_config(tmp_path / "techwright.yml")


def test_the_release_command_freezes_commits_and_verifies(repo, capsys, monkeypatch):
    monkeypatch.chdir(repo)
    monkeypatch.setattr(freeze, "render_with_techwright", fake_render)
    assert run_release(["docs/pump.md", "--format", "html", "--commit"]) == 0
    assert "frozen    SN-PR-001 1.0.0" in capsys.readouterr().out
    assert run("log", "-1", "--format=%s", cwd=repo).strip() == "Release SN-PR-001 v1.0.0: the frozen files"
    assert run("ls-files", "releases", cwd=repo).split() == [
        "releases/SN-PR-001/1.0.0/SHA256SUMS", "releases/SN-PR-001/1.0.0/SN-PR-001-v1.0.0.html",
        "releases/SN-PR-001/1.0.0/release.json",
    ]  # fmt: skip
    assert run_release(["docs/pump.md", "--verify"]) == 0
    assert run_release(["docs/pump.md"]) == 2
    assert "frozen already" in capsys.readouterr().err


# --- publishing --------------------------------------------------------------------------------------


class FakeReleases:
    def __init__(self):
        self.calls, self.uploads = [], []

    def api(self, method, url, headers, data=None):
        self.calls.append((method, url.removeprefix("https://api.github.com"), data))
        if url.endswith("/releases"):
            return 201, {"id": 5, "html_url": "https://github.com/acme/pump/releases/tag/x",
                         "upload_url": "https://uploads.github.com/repos/acme/pump/releases/5/assets{?name,label}"}  # fmt: skip
        return 404, {}

    def upload(self, url, headers, data, content_type):
        self.uploads.append((url, len(data), content_type))
        return 201, {"browser_download_url": "https://github.com/dl/" + url.rsplit("=", 1)[1]}


def _hub(tmp_path, monkeypatch, github_repo=True):
    store = Store(tmp_path / "hub.sqlite")
    alice = store.add_user("alice", "Alice", "alice@example.com", password="correct horse")
    saver = Saver(store, Notifier(store, send=lambda url, message: None), quiet=0, poll=0)
    monkeypatch.setattr(saver, "_token", lambda user: "token")
    monkeypatch.setattr(reviewing, "repository", lambda folder: ("acme", "pump") if github_repo else None)
    fake = FakeReleases()
    reviews = reviewing.Reviews(saver, GitHubApp("id", "secret", api=fake.api, upload=fake.upload))
    return alice, saver, reviews, fake


def test_on_github_the_frozen_files_go_to_a_release_not_marked_latest_in_a_source_repo(repo, tmp_path, monkeypatch):
    alice, saver, reviews, fake = _hub(tmp_path, monkeypatch)
    release = approval.releases(repo, "SN-PR-001")[0]
    folder = tmp_path / "server" / "SN-PR-001" / "1.0.0"
    freeze.freeze(repo, "SN-PR-001", into=folder, render=fake_render)
    done = publish(repo, folder, release, alice, saver, reviews, latest=False)
    method, path, data = fake.calls[0]
    assert (method, path, data["tag_name"], data["make_latest"]) == (
        "POST",
        "/repos/acme/pump/releases",
        "SN-PR-001/v1.0.0",
        "false",
    )
    assert data["name"] == "SN-PR-001 v1.0.0: Pump" and "SHA-256" in data["body"]
    assert [u[0].rsplit("=", 1)[1] for u in fake.uploads] == [
        "SN-PR-001-v1.0.0.docx",
        "SN-PR-001-v1.0.0.pdf",
        "SHA256SUMS",
    ]
    assert done["files"][0]["url"] == "https://github.com/dl/SN-PR-001-v1.0.0.docx"
    assert json.loads((folder / freeze.RECORD).read_text(encoding="utf-8"))["release_url"].endswith("/tag/x")
    assert not (repo / "releases").exists()


def test_without_github_the_frozen_files_are_committed(repo, tmp_path, monkeypatch):
    alice, saver, reviews, _ = _hub(tmp_path, monkeypatch, github_repo=False)
    release = approval.releases(repo, "SN-PR-001")[0]
    frozen = freeze.freeze(repo, "SN-PR-001", render=fake_render)
    done = publish(repo, frozen.folder, release, alice, saver, reviews)
    assert done["kind"] == "folder" and done["folder"] == "releases/SN-PR-001/1.0.0"
    assert run("log", "-1", "--format=%an %s", cwd=repo).strip() == "Alice Release SN-PR-001 v1.0.0: the frozen files"


# --- the library ---------------------------------------------------------------------------------------


def test_the_library_lists_approved_versions_and_serves_their_frozen_files(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from techwright.web.app import Settings, create_app
    from techwright.web.jobs import JobManager

    workspace = tmp_path / "ws"
    project = workspace / "demo"
    (project / "docs").mkdir(parents=True)
    (project / "docs" / "pump.md").write_text(PAGE, encoding="utf-8")
    (project / "docs" / "draft.md").write_text(PAGE.replace("SN-PR-001", "SN-PR-002"), encoding="utf-8")
    run("init", "-q", "-b", "main", cwd=project)
    run("add", "-A", cwd=project)
    run("-c", "user.name=Seed", "-c", "user.email=s@x", "commit", "-q", "-m", "Start", cwd=project)
    approval.approve(approval.plan(project / "docs" / "pump.md"), "Alice", "alice@example.com")
    page = project / "docs" / "pump.md"
    page.write_text(page.read_text(encoding="utf-8") + "\n## Use\n\nPress start.\n", encoding="utf-8")
    approval.approve(approval.plan(page), "Bob", "bob@example.com")
    freeze.freeze(project, "SN-PR-001", "1.1.0", render=fake_render)

    app = create_app(Settings(root=workspace, git_loop=False, freeze_on_approve=False), JobManager(1, timeout=60))
    with TestClient(app) as client:
        assert "Approved documents" in client.get("/library").text
        docs = client.get("/api/library").json()
        assert [d["number"] for d in docs] == ["SN-PR-001"]  # the draft has no release
        doc = docs[0]
        assert (doc["title"], doc["status"], doc["page"]) == ("Pump", "Approved", "demo/docs/pump.md")
        assert [v["version"] for v in doc["versions"]] == ["1.1.0", "1.0.0"]
        assert doc["versions"][0]["frozen"] and not doc["versions"][1]["frozen"]
        assert doc["versions"][0]["approver"] == "Bob <bob@example.com>"
        name = doc["versions"][0]["files"][0]["name"]
        params = {"project": "demo", "number": "SN-PR-001", "version": "1.1.0", "name": name}
        got = client.get("/api/library/file", params=params)
        assert got.status_code == 200 and got.text.startswith("docx\n")
        assert client.get("/api/library/file", params={**params, "name": "release.json"}).status_code == 404
        assert client.get("/api/library/file", params={**params, "version": "1.0.0"}).status_code == 404
        refused = client.post("/api/release", json={"path": "demo/docs/pump.md"})
        assert refused.status_code == 409 and "does not freeze" in refused.json()["error"]


# --- spaces in a source repository ---------------------------------------------------------------------


def test_a_source_repository_and_the_files_a_pull_request_may_touch(tmp_path):
    (tmp_path / "techwright.yml").write_text("spaces:\n  design:\n    path: design\n  user:\n    path: userdocs\n",
                                             encoding="utf-8")  # fmt: skip
    (tmp_path / "design").mkdir()
    (tmp_path / "userdocs").mkdir()
    assert source.is_source_repository(tmp_path) and sorted(source.space_folders(tmp_path)) == ["design", "userdocs"]
    files = ["design/a.md", "userdocs/x/b.md", "doc-numbers.yml", ".reviews/docs/design/x.yml",
             "releases/SN-1/1.0.0/release.json", "src/main.c", "designs.md"]  # fmt: skip
    assert source.outside_docs(tmp_path, files) == ["src/main.c", "designs.md"]
    (tmp_path / "techwright.yml").write_text("spaces:\n  all:\n    path: .\n", encoding="utf-8")
    assert not source.is_source_repository(tmp_path) and source.outside_docs(tmp_path, ["src/main.c"]) == []
    assert not source.is_source_repository(tmp_path / "design")


def _private_key() -> str:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                             serialization.NoEncryption()).decode()  # fmt: skip


def test_the_app_signs_its_own_token_to_act_as_a_bypass_actor():
    pytest.importorskip("cryptography")
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding

    pem = _private_key()
    seen = []

    def api(method, url, headers, data=None):
        seen.append((method, url, headers["Authorization"]))
        if url.endswith("/repos/acme/pump/installation"):
            return 200, {"id": 42}
        if url.endswith("/app/installations/42/access_tokens"):
            return 201, {"token": "ghs_app"}
        return 404, {}

    app = GitHubApp("id", "secret", api=api, app_id="1234", private_key=pem)
    assert app.installation_token("acme", "pump") == "ghs_app"
    jwt = seen[0][2].removeprefix("Bearer ")
    head, claims, signature = jwt.split(".")
    padded = lambda part: base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))  # noqa: E731
    body = json.loads(padded(claims))
    assert json.loads(padded(head))["alg"] == "RS256" and body["iss"] == "1234" and body["exp"] - body["iat"] == 600
    public = serialization.load_pem_private_key(pem.encode(), None).public_key()
    public.verify(padded(signature), f"{head}.{claims}".encode(), padding.PKCS1v15(), hashes.SHA256())
    with pytest.raises(Exception, match="not set"):
        GitHubApp("id", "secret").app_jwt()


def test_approve_does_not_merge_a_pull_request_that_touches_code_and_merges_docs_as_the_app(tmp_path, monkeypatch):
    pytest.importorskip("cryptography")
    from techwright.hub.approving import merge_on_github
    from techwright.hub.changes import Change

    main = tmp_path / "repo"
    (main / "design").mkdir(parents=True)
    (main / "techwright.yml").write_text("spaces:\n  design:\n    path: design\n", encoding="utf-8")
    store = Store(tmp_path / "hub.sqlite")
    alice = store.add_user("alice", "Alice", "alice@example.com", password="correct horse")
    saver = Saver(store, Notifier(store, send=lambda url, message: None), quiet=0, poll=0)
    monkeypatch.setattr(saver, "_token", lambda user: "user-token")
    monkeypatch.setattr(reviewing, "repository", lambda folder: ("acme", "pump"))
    files, merged = [{"filename": "design/a.md"}, {"filename": "src/main.c"}], []

    def api(method, url, headers, data=None):
        if url.endswith("/pulls/3/files?per_page=100"):
            return 200, files
        if url.endswith("/repos/acme/pump/installation"):
            return 200, {"id": 42}
        if url.endswith("/access_tokens"):
            return 201, {"token": "app-token"}
        if url.endswith("/pulls/3/merge"):
            merged.append(headers["Authorization"])
            return 200, {"sha": "abc"}
        return 404, {}

    github = GitHubApp("id", "secret", api=api, app_id="1234", private_key=_private_key())
    reviews = reviewing.Reviews(saver, github)
    change = Change("repo", "adr", "docs/design/adr", tmp_path / "wt")
    with pytest.raises(approval.ApprovalError, match=r"outside the docs folders \(src/main.c\)"):
        merge_on_github(main, change, {"number": 3}, alice, reviews)
    assert merged == []
    files.pop()
    merge_on_github(main, change, {"number": 3}, alice, reviews)
    assert merged == ["Bearer app-token"]


def test_document_tags_do_not_count_as_code_versions(repo):
    run("tag", "v2.1.0", cwd=repo)
    assert approval.code_version(repo) == "v2.1.0"  # SN-PR-001/v1.0.0 is a document's
    assert Path(repo / "docs" / "pump.md").is_file()
