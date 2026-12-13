"""Review: the review file, comments anchored to sections, and the same through a GitHub pull request."""

from __future__ import annotations

import subprocess

import pytest

from techwright import review as rf
from techwright.hub import reviewing
from techwright.hub.changes import Changes
from techwright.hub.github import GitHubApp
from techwright.hub.notify import Notifier
from techwright.hub.saving import Saver
from techwright.hub.store import Store

PAGE = """---
title: Pump
status: Draft
---

# Pump

## Install

Put the pump on the base
and bolt it down firmly.

## Use

Press start.
"""


def run(*args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def test_a_comment_finds_its_section_and_line_again_after_edits():
    comment_section = rf.section_of(PAGE, "base and bolt")
    assert comment_section == "Pump > Install"
    assert rf.anchor(PAGE, comment_section, "base and bolt") == 10
    moved = PAGE.replace("# Pump\n", "# Pump\n\nA new paragraph.\n\nAnd another.\n")
    assert rf.anchor(moved, comment_section, "base and bolt") == 14
    assert rf.anchor(PAGE, "Pump > Use", "") == 13  # no quote: the heading
    assert rf.anchor(PAGE.replace("## Use\n\nPress start.\n", ""), "Pump > Use", "Press start") is None
    assert rf.section_at(PAGE, 14) == "Pump > Use"


def test_the_review_file_keeps_comments_replies_and_resolved(tmp_path):
    made = rf.start(tmp_path, "docs/design/pump", "Alice <a@x>", "Pump limits")
    assert made.state == "open" and rf.review_path(tmp_path, "docs/design/pump").is_file()
    review = rf.load(tmp_path, "docs/design/pump")
    first = rf.add_comment(review, "docs/pump.md", "Which bolts?", "Bob <b@x>", quote="bolt it  down", page_text=PAGE)
    second = rf.add_comment(review, "docs/pump.md", "Say how long.", "Bob <b@x>", section="Pump > Use")
    rf.reply(review, first.id, "The four M8 bolts.", "Alice <a@x>")
    rf.resolve(review, first.id)
    rf.save(tmp_path, review)
    again = rf.load(tmp_path, "docs/design/pump")
    assert [c.id for c in again.comments] == ["c1", "c2"] and second.section == "Pump > Use"
    assert (again.comments[0].section, again.comments[0].quote) == ("Pump > Install", "bolt it down")
    assert again.comments[0].resolved and again.comments[0].replies[0].text == "The four M8 bolts."
    assert again.open_comments() == [again.comments[1]]
    with pytest.raises(rf.ReviewError):
        rf.reply(again, "c9", "x", "me")
    with pytest.raises(rf.ReviewError):
        rf.review_path(tmp_path, "../x")


# --- the hub, with a review file ---------------------------------------------------------------------


@pytest.fixture
def client(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from techwright.web.app import Settings, create_app
    from techwright.web.jobs import JobManager

    workspace = tmp_path / "ws"
    project = workspace / "demo"
    (project / "docs").mkdir(parents=True)
    (project / "docs" / "pump.md").write_text(PAGE.replace("title: Pump", "title: Pump\ndocument_number: SN-1"),
                                              encoding="utf-8")  # fmt: skip
    run("init", "-q", "-b", "main", cwd=project)
    run("add", "-A", cwd=project)
    run("-c", "user.name=Seed", "-c", "user.email=seed@example.com", "commit", "-q", "-m", "Start", cwd=project)
    app = create_app(Settings(root=workspace, git_loop=False, freeze_on_approve=False), JobManager(1, timeout=60))
    with TestClient(app) as test_client:
        test_client.project = project
        yield test_client


def test_review_with_a_file_then_approve_removes_it_from_the_branch(client):
    change = client.post("/api/changes", json={"project": "demo", "title": "Bolts"}).json()
    page = f"{change['name']}/docs/pump.md"
    assert client.get("/api/review", params={"path": "demo/docs/pump.md"}).status_code == 400
    status = client.get("/api/review", params={"path": page}).json()
    assert (status["kind"], status["requested"], status["comments"]) == ("file", False, [])
    assert client.post("/api/review/comment", json={"path": page, "text": "x"}).status_code == 409

    done = client.post("/api/review", json={"path": page, "title": "Bolts"}).json()
    assert (done["kind"], done["file"]) == ("file", ".reviews/docs/demo/bolts.yml")
    worktree = client.app.state.changes.get("demo", "bolts").path
    assert "status: In review" in (worktree / "docs" / "pump.md").read_text(encoding="utf-8")
    assert "Request review: Bolts" in run("log", "-1", "--format=%s", cwd=worktree)

    made = client.post(
        "/api/review/comment", json={"path": page, "text": "Which bolts?", "quote": "bolt it down"}
    ).json()
    assert (made["section"], made["line"]) == ("Pump > Install", 12)
    assert client.post("/api/review/reply", json={"path": page, "comment": made["id"], "text": "M8"}).is_success
    assert client.post("/api/review/resolve", json={"path": page, "comment": made["id"]}).is_success
    shown = client.get("/api/review", params={"path": page}).json()
    assert shown["requested"] and shown["comments"][0]["resolved"]
    assert shown["comments"][0]["replies"][0]["text"] == "M8" and shown["comments"][0]["line"] == 12

    approved = client.post("/api/approve", json={"path": page}).json()
    assert approved["merged"] == "docs/demo/bolts" and approved["tag"] == "SN-1/v1.0.0"
    assert not (client.project / ".reviews").exists()
    assert "Review done" in run("log", "--format=%s", "docs/demo/bolts", cwd=client.project)


# --- the hub, with a pull request on GitHub ------------------------------------------------------------


class FakeGitHub:
    """GitHub's REST and GraphQL answers for one repository, acme/pump, kept in memory."""

    def __init__(self):
        self.pulls, self.comments, self.threads, self.calls = [], [], {}, []

    def __call__(self, method, url, headers, data=None):
        path = url.removeprefix("https://api.github.com")
        self.calls.append((method, path, data))
        if path.startswith("/repos/acme/pump/pulls?"):
            return 200, [p for p in self.pulls if p["state"] == "open"]
        if path == "/repos/acme/pump/pulls" and method == "POST":
            pull = {"number": 7, "html_url": "https://github.com/acme/pump/pull/7", "state": "open",
                    "head": {"ref": data["head"], "sha": "abc"}, "base": {"ref": data["base"]}}  # fmt: skip
            self.pulls.append(pull)
            return 201, pull
        if path.startswith("/repos/acme/pump/pulls/7/comments") and method == "GET":
            return 200, self.comments
        if path == "/repos/acme/pump/pulls/7/comments" and method == "POST":
            if data.get("line") == 99:
                return 422, {"message": "line not in the diff"}
            made = {"id": 100 + len(self.comments), "path": data["path"], "line": data.get("line"),
                    "body": data["body"], "user": {"login": "alice"}, "created_at": "2026-12-13T10:00:00Z"}  # fmt: skip
            self.comments.append(made)
            self.threads[made["id"]] = [f"T{made['id']}", False]
            return 201, made
        if path.startswith("/repos/acme/pump/pulls/7/comments/") and path.endswith("/replies"):
            parent = int(path.split("/")[-2])
            made = {"id": 200 + len(self.comments), "path": "docs/pump.md", "in_reply_to_id": parent, "body": data["body"],
                    "user": {"login": "bob"}, "created_at": "2026-12-13T11:00:00Z"}  # fmt: skip
            self.comments.append(made)
            return 201, made
        if path == "/graphql":
            if data["query"].startswith("mutation"):
                for thread in self.threads.values():
                    if thread[0] == data["variables"]["id"]:
                        thread[1] = "unresolve" not in data["query"]
                return 200, {"data": {}}
            nodes = [{"id": t[0], "isResolved": t[1], "comments": {"nodes": [{"databaseId": cid}]}}
                     for cid, t in self.threads.items()]  # fmt: skip
            return 200, {"data": {"repository": {"pullRequest": {"reviewThreads": {"nodes": nodes}}}}}
        if path == "/repos/acme/pump/issues/7/comments":
            return 201, {"id": 1}
        if path == "/repos/acme/pump/pulls/7/merge":
            self.pulls[0]["state"] = "merged"
            return 200, {"sha": "def", "merged": True}
        return 404, {"message": "Not Found"}


def test_review_on_github_is_the_pull_request_and_its_threads(tmp_path, monkeypatch):
    store = Store(tmp_path / "hub.sqlite")
    alice = store.add_user("alice", "Alice", "alice@example.com", password="correct horse")
    saver = Saver(store, Notifier(store, send=lambda url, message: None), quiet=0, poll=0)
    monkeypatch.setattr(saver, "_token", lambda user: "token")
    monkeypatch.setattr(reviewing, "repository", lambda folder: ("acme", "pump"))
    fake = FakeGitHub()
    reviews = reviewing.Reviews(saver, GitHubApp("id", "secret", api=fake))

    project = tmp_path / "ws" / "demo"
    (project / "docs").mkdir(parents=True)
    (project / "docs" / "pump.md").write_text(PAGE, encoding="utf-8")
    run("init", "-q", "-b", "main", cwd=project)
    run("add", "-A", cwd=project)
    run("-c", "user.name=Seed", "-c", "user.email=s@x", "commit", "-q", "-m", "Start", cwd=project)
    change = Changes(tmp_path / "ws").start("demo", "demo", "Bolts", "Alice", "alice@example.com")

    assert reviews.status(project, change, alice) == {"kind": "github", "requested": False, "number": None, "url": None}
    done = reviews.request(project, change, alice, "Bolts", "docs/pump.md")
    assert (done["kind"], done["number"]) == ("github", 7)
    assert fake.calls[-1][2]["head"] == "docs/demo/bolts" and fake.calls[-1][2]["base"] == "main"
    assert not (change.path / ".reviews").exists()

    made = reviews.comment(project, change, alice, "docs/pump.md", "Which bolts?", quote="bolt it down")
    assert (made["section"], made["line"]) == ("Pump > Install", 11)
    posted = fake.comments[0]
    assert posted["line"] == 11 and posted["body"].startswith("> bolt it down")
    reviews.reply(project, change, alice, made["id"], "M8")
    reviews.resolve(project, change, alice, made["id"])
    shown = reviews.comments(project, change, alice, "docs/pump.md")
    assert len(shown) == 1 and shown[0]["resolved"] and shown[0]["replies"][0]["text"] == "M8"
    assert shown[0]["section"] == "Pump > Install"

    fake.comments.append({"id": 300, "path": "docs/pump.md", "line": 14, "body": "Press what?", "user": {"login": "bob"},
                          "created_at": "2026-12-13T12:00:00Z"})  # fmt: skip
    assert reviews.comments(project, change, alice)[1]["section"] == "Pump > Use"
    assert reviews.close_for_merge(project, change, alice)["number"] == 7


def test_approve_on_github_merges_the_pull_request_there_and_records_the_approval(tmp_path, monkeypatch):
    from techwright.hub.approving import approve_in_hub

    bare = tmp_path / "remote.git"
    run("init", "-q", "--bare", "-b", "main", str(bare), cwd=tmp_path)
    project = tmp_path / "ws" / "demo"
    run("clone", "-q", str(bare), str(project), cwd=tmp_path)
    (project / "docs").mkdir()
    (project / "docs" / "pump.md").write_text(PAGE.replace("title: Pump", "title: Pump\ndocument_number: SN-1"),
                                              encoding="utf-8")  # fmt: skip
    run("add", "-A", cwd=project)
    run("-c", "user.name=Seed", "-c", "user.email=s@x", "commit", "-q", "-m", "Start", cwd=project)
    run("push", "-q", "-u", "origin", "main", cwd=project)

    store = Store(tmp_path / "hub.sqlite")
    alice = store.add_user("alice", "Alice", "alice@example.com", password="correct horse")
    saver = Saver(store, Notifier(store, send=lambda url, message: None), quiet=0, poll=0)
    monkeypatch.setattr(saver, "_token", lambda user: "token")
    monkeypatch.setattr(reviewing, "repository", lambda folder: ("acme", "pump"))
    fake = FakeGitHub()
    merger = tmp_path / "github"
    run("clone", "-q", str(bare), str(merger), cwd=tmp_path)

    def merge_on_github(method, url, headers, data=None):
        if url.endswith("/pulls/7/merge"):  # what GitHub does: squash the branch onto main
            run("fetch", "-q", "origin", cwd=merger)
            run("merge", "-q", "--squash", "origin/docs/demo/bolts", cwd=merger)
            run(
                "-c", "user.name=GitHub", "-c", "user.email=g@x", "commit", "-q", "-m", data["commit_title"], cwd=merger
            )
            run("push", "-q", "origin", "HEAD:main", cwd=merger)
        return fake(method, url, headers, data)

    reviews = reviewing.Reviews(saver, GitHubApp("id", "secret", api=merge_on_github))
    change = Changes(tmp_path / "ws").start("demo", "demo", "Bolts", "Alice", "alice@example.com")
    page = change.path / "docs" / "pump.md"
    page.write_text(page.read_text(encoding="utf-8") + "\n## Service\n\nOil it.\n", encoding="utf-8")
    saver.edited(change.path, page, alice)
    reviews.request(project, change, alice, "Bolts")

    done = approve_in_hub(project, "docs/pump.md", alice, saver, lambda folder: None, change, reviews=reviews)
    assert (done.merged, done.pull["number"], done.release.tag, done.pushed) == (
        "docs/demo/bolts",
        7,
        "SN-1/v1.0.0",
        True,
    )
    assert "## Service" in (project / "docs" / "pump.md").read_text(encoding="utf-8")
    assert run("log", "-2", "--format=%s", "main", cwd=bare).splitlines() == ["Approve SN-1 v1.0.0: Pump", "Bolts (#7)"]
    assert run("tag", "--list", cwd=bare).split() == ["SN-1/v1.0.0"]
    record = fake.calls[-1]
    assert record[1] == "/repos/acme/pump/issues/7/comments" and "tag `SN-1/v1.0.0`" in record[2]["body"]
