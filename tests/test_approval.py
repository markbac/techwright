"""Approving controlled documents: the suggested version, release tags, the revision history, and Approve in the hub."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from techwright import approval
from techwright.approve_cli import run_approve, run_releases
from techwright.generators.builtin import revision_history
from techwright.hub.git import git

PAGE = """---
title: Pump
document_number: SN-PR-001
status: Draft
owner: alice
---

# Pump

## Install

Put the pump on the base and bolt it down firmly with the four bolts.

## Use

Press start and wait for the light.
"""


def run(*args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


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
    run("tag", "v1.2.0", cwd=folder)
    return folder


def edit(page: Path, old: str, new: str) -> None:
    page.write_text(page.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")


def approve(page: Path, **kwargs) -> approval.Release:
    return approval.approve(approval.plan(page, **kwargs), "Alice", "alice@example.com")


# --- versions ------------------------------------------------------------------------------------


@pytest.mark.parametrize(("level", "expected"), [("patch", "1.2.4"), ("minor", "1.3.0"), ("major", "2.0.0")])
def test_bump(level, expected):
    assert approval.bump("1.2.3", level) == expected


def test_the_level_is_suggested_from_the_section_changes():
    base = "# A\n\nOne two three four five six seven eight.\n\n## B\n\nNine ten.\n"
    assert approval.suggest(base, base.replace("eight", "eighty"))[0] == "patch"
    assert approval.suggest(base, base + "\n## C\n\nNew.\n")[0] == "minor"
    rewritten = base.replace("One two three four five six seven eight.", "Something else entirely now.")
    assert approval.suggest(base, rewritten)[0] == "minor"
    assert approval.suggest(base, base.replace("## B", "## Bee"))[0] == "major"
    assert approval.suggest(base, "# A\n\nOne two three four five six seven eight.\n")[0] == "major"
    level, changes, reasons = approval.suggest(base, base)
    assert (level, changes) == ("patch", []) and "front matter" in reasons[0]


def test_set_fields_keeps_the_other_lines_and_adds_what_is_missing():
    text = "---\ntitle: Pump  # the title\nstatus: Draft\napprovers:\n- bob\n---\n\n# Pump\n"
    out = approval.set_fields(text, {"status": "Approved", "version": "1.0.0"})
    assert out == "---\ntitle: Pump  # the title\nstatus: Approved\napprovers:\n- bob\nversion: 1.0.0\n---\n\n# Pump\n"
    assert approval.set_fields("# Bare\n", {"status": "In review"}).startswith("---\nstatus: In review\n---\n# Bare")
    assert 'title: "a: b"' in approval.set_fields("---\ntitle: x\n---\n", {"title": "a: b"})


# --- approving -----------------------------------------------------------------------------------


def test_approving_tags_the_commit_and_the_next_versions_follow_the_changes(repo):
    page = repo / "docs" / "pump.md"
    first = approve(page)
    assert (first.version, first.tag, first.applies_to) == ("1.0.0", "SN-PR-001/v1.0.0", "v1.2.0")
    text = page.read_text(encoding="utf-8")
    assert "status: Approved" in text and "version: 1.0.0" in text
    assert run("tag", "--points-at", "HEAD", cwd=repo).split() == ["SN-PR-001/v1.0.0"]
    assert run("log", "-1", "--format=%an %s", cwd=repo).strip() == "Alice Approve SN-PR-001 v1.0.0: Pump"

    assert approval.plan(page).problems == ["Nothing has changed since version 1.0.0"]
    edit(page, "firmly", "tightly")
    plan = approval.plan(page)
    assert (plan.suggested, plan.version, plan.how) == ("patch", "1.0.1", "suggested")
    approve(page)
    edit(page, "Press start", "Press the green start button")
    assert approve(page, level="major").version == "2.0.0"
    edit(page, "version: 2.0.0", "version: 3.5.0")
    edit(page, "the light", "the green light")
    plan = approval.plan(page)
    assert (plan.version, plan.how) == ("3.5.0", "front matter")
    assert approval.plan(page, version="1.9.0").problems == ["Version 1.9.0 is not higher than the last release, 2.0.0"]

    found = approval.releases(repo, "SN-PR-001")
    assert [r.version for r in found] == ["1.0.0", "1.0.1", "2.0.0"]
    assert found[1].approver == "Alice <alice@example.com>" and found[1].path == "docs/pump.md"
    assert (found[1].level, found[2].level) == ("patch", "major")


def test_a_page_without_a_number_or_a_closed_one_is_refused(repo):
    page = repo / "docs" / "pump.md"
    edit(page, "document_number: SN-PR-001\n", "")
    assert "no document_number" in approval.plan(page).problems[0]
    page.write_text(PAGE.replace("Draft", "Withdrawn"), encoding="utf-8")
    assert approval.plan(page).problems == ["The page is Withdrawn: it is not approved again"]
    with pytest.raises(approval.ApprovalError):
        approve(page)


def test_the_code_version_is_the_latest_code_tag_not_a_document_tag(repo):
    run("tag", "2.0.0", cwd=repo)
    run("tag", "SN-PR-009/v9.0.0", cwd=repo)
    run("tag", "nightly", cwd=repo)
    assert approval.code_version(repo) == "2.0.0"
    assert approval.plan(repo / "docs" / "pump.md", applies_to="v3").applies_to == "v3"


def test_the_revision_history_lists_each_version_and_what_changed(repo):
    page = repo / "docs" / "pump.md"
    approve(page)
    page.write_text(page.read_text(encoding="utf-8") + "\n## Service\n\nOil it.\n", encoding="utf-8")
    approve(page)
    edit(page, "## Use", "## Operate")
    approve(page)
    spec = SimpleNamespace(options={"document": "docs/pump.md"}, output=repo / "docs" / "history.md")
    out = revision_history(spec, SimpleNamespace(root=repo))
    rows = [line for line in out.splitlines() if line.startswith("| ") and "Version" not in line]
    assert rows[0].startswith("| 2.0.0 |") and "renamed Pump > Use to Pump > Operate" in rows[0]
    assert rows[1].startswith("| 1.1.0 |") and "added Pump > Service" in rows[1]
    assert rows[2].startswith("| 1.0.0 |") and "First release" in rows[2] and "| Alice | v1.2.0 |" in rows[2]


def test_the_cli_says_what_it_would_do_then_does_it(repo, capsys, monkeypatch):
    monkeypatch.chdir(repo)
    assert run_approve(["docs/pump.md", "--dry-run", "--format", "json"]) == 0
    shown = json.loads(capsys.readouterr().out)
    assert (shown["version"], shown["tag"], shown["approved"]) == ("1.0.0", "SN-PR-001/v1.0.0", None)
    assert git(repo, "tag", "--list", "SN-*").strip() == ""
    assert run_approve(["docs/pump.md", "--name", "Carol", "--email", "carol@example.com", "--note", "Signed off"]) == 0
    assert "approved  SN-PR-001/v1.0.0 by Carol <carol@example.com>" in capsys.readouterr().out
    assert run_approve(["docs/pump.md"]) == 1  # nothing new
    assert "Nothing has changed since version 1.0.0" in capsys.readouterr().out
    assert run_releases(["docs/pump.md", "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["approver"] == "Carol <carol@example.com>"
    assert run_releases(["docs/pump.md"]) == 0
    assert capsys.readouterr().out.startswith("1.0.0")


# --- the hub ---------------------------------------------------------------------------------------


def test_approve_in_the_hub_merges_the_change_then_tags_the_project(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from techwright.web.app import Settings, create_app
    from techwright.web.jobs import JobManager

    workspace = tmp_path / "ws"
    project = workspace / "demo"
    (project / "docs").mkdir(parents=True)
    (project / "docs" / "pump.md").write_text(PAGE, encoding="utf-8")
    run("init", "-q", "-b", "main", cwd=project)
    run("add", "-A", cwd=project)
    run("-c", "user.name=Seed", "-c", "user.email=seed@example.com", "commit", "-q", "-m", "Start", cwd=project)
    app = create_app(Settings(root=workspace, git_loop=False, freeze_on_approve=False), JobManager(1, timeout=60))
    with TestClient(app) as client:
        plan = client.get("/api/approval", params={"path": "demo/docs/pump.md"}).json()
        assert (plan["version"], plan["may_approve"], plan["releases"]) == ("1.0.0", True, [])
        done = client.post("/api/approve", json={"path": "demo/docs/pump.md"}).json()
        assert (done["tag"], done["merged"], done["pushed"]) == ("SN-PR-001/v1.0.0", None, False)

        change = client.post("/api/changes", json={"project": "demo", "title": "Service"}).json()
        page = f"{change['name']}/docs/pump.md"
        text = client.get("/api/file", params={"path": page}).json()["text"]
        assert client.put("/api/file", json={"path": page, "text": text + "\n## Service\n\nOil it.\n"}).is_success
        plan = client.get("/api/approval", params={"path": page}).json()
        assert (plan["suggested"], plan["version"]) == ("minor", "1.1.0")
        assert plan["releases"][0]["version"] == "1.0.0"
        done = client.post("/api/approve", json={"path": page, "applies_to": "v4"}).json()
        assert (done["tag"], done["merged"], done["applies_to"]) == ("SN-PR-001/v1.1.0", "docs/demo/service", "v4")
        main_text = (project / "docs" / "pump.md").read_text(encoding="utf-8")
        assert "## Service" in main_text and "version: 1.1.0" in main_text
        assert run("tag", "--points-at", "HEAD", cwd=project).split() == ["SN-PR-001/v1.1.0"]
        refused = client.post("/api/approve", json={"path": "demo/docs/pump.md"})
        assert refused.status_code == 409 and "Nothing has changed" in refused.json()["error"]
