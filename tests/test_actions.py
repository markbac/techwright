"""GitHub Actions: the reusable docs workflows, their callers from init, `techwright ci`, and the webhook relay."""

from __future__ import annotations

import datetime
import hashlib
import hmac
import json
import subprocess
from pathlib import Path

import pytest
import yaml

from techwright import __version__, ci_cli, workflows
from techwright.hub import webhook
from techwright.init import run_init

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
REUSABLE = ("docs-check", "docs-site", "docs-release", "docs-review-due")


def run(*args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def first_commit(folder: Path) -> None:
    run("-c", "user.name=Seed", "-c", "user.email=seed@example.com", "commit", "-q", "--allow-empty", "-m", "Start",
        cwd=folder)  # fmt: skip


def triggers(path: Path) -> dict:
    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    return loaded.get("on", loaded.get(True))  # YAML 1.1 reads a bare `on` as True


# --- the workflows themselves -----------------------------------------------------------------------------------


@pytest.mark.parametrize("name", REUSABLE)
def test_each_docs_workflow_is_reusable_and_pins_its_actions(name):
    path = WORKFLOWS / f"{name}.yml"
    assert "workflow_call" in triggers(path)
    text = path.read_text(encoding="utf-8")
    for line in text.splitlines():
        if line.strip().startswith(("- uses:", "uses:")):
            ref = line.split("uses:")[1].split("#")[0].strip()
            assert len(ref.rsplit("@", 1)[1]) == 40, f"{name}: {ref} is not pinned to a commit"


def test_the_release_workflow_checks_the_tag_is_the_version_and_moves_the_major_tag():
    text = (WORKFLOWS / "release.yml").read_text(encoding="utf-8")
    assert "techwright.__version__" in text and 'git push --force origin "refs/tags/$major"' in text
    assert triggers(WORKFLOWS / "release.yml")["push"]["tags"] == ["v[0-9]+.[0-9]+.[0-9]+"]


def test_the_version_is_ahead_of_every_release_tag():
    tags = run("tag", "--list", "v*.*.*", cwd=ROOT).split()
    if not tags:
        pytest.skip("no release tags in this clone")
    released = max(tuple(int(n) for n in t[1:].split(".")) for t in tags if t[1:].replace(".", "").isdigit())
    assert tuple(int(n) for n in __version__.split(".")) >= released


def test_tools_publishes_the_images_by_hash_on_main():
    text = (WORKFLOWS / "tools.yml").read_text(encoding="utf-8")
    assert "packages: write" in text and "techwright tools push --science --registry" in text
    assert triggers(WORKFLOWS / "tools.yml")["push"]["branches"] == ["main"]


# --- the callers init writes -------------------------------------------------------------------------------------


def test_init_writes_one_check_caller_and_the_others_for_a_docs_repository(tmp_path):
    assert run_init([str(tmp_path / "docs"), "-y", "--site", "mkdocs", "--workflows", "-q"]) == 0
    folder = tmp_path / "docs" / ".github"
    names = sorted(p.name for p in (folder / "workflows").iterdir())
    assert names == ["docs-check.yml", "docs-release.yml", "docs-review-due.yml", "docs-site.yml"]
    check = yaml.safe_load((folder / "workflows" / "docs-check.yml").read_text(encoding="utf-8"))
    assert (
        check["jobs"]["docs"]["uses"] == f"markbac/techwright/.github/workflows/docs-check.yml@{workflows.major_ref()}"
    )
    assert not triggers(folder / "workflows" / "docs-check.yml")["pull_request"]  # every path
    assert yaml.safe_load((folder / "dependabot.yml").read_text(encoding="utf-8"))["updates"][0][
        "package-ecosystem"
    ] == ("github-actions")


def test_in_a_source_repository_each_space_gets_a_check_filtered_to_its_folder(tmp_path):
    (tmp_path / "design").mkdir()
    (tmp_path / "userdocs").mkdir()
    (tmp_path / "techwright.yml").write_text(
        "spaces:\n  design:\n    path: design\n  user:\n    path: userdocs\n", encoding="utf-8"
    )
    (tmp_path / ".github" / "workflows").mkdir(parents=True)
    (tmp_path / ".github" / "workflows" / "docs-release.yml").write_text("# mine\n", encoding="utf-8")
    assert run_init([str(tmp_path), "--workflows", "-q"]) == 0
    made = tmp_path / ".github" / "workflows"
    assert (made / "docs-release.yml").read_text(encoding="utf-8") == "# mine\n"  # kept
    design = triggers(made / "docs-check-design.yml")["pull_request"]["paths"]
    assert design == ["design/**", "techwright.yml", "doc-numbers.yml"]
    assert yaml.safe_load((made / "docs-check-user.yml").read_text(encoding="utf-8"))["jobs"]["docs"]["with"] == {
        "space": "user"
    }
    assert not (made / "docs-site.yml").exists()  # no site


# --- techwright ci --------------------------------------------------------------------------------------------------


def test_ci_folders_and_tag(tmp_path, monkeypatch, capsys):
    (tmp_path / "design").mkdir()
    (tmp_path / "techwright.yml").write_text("spaces:\n  design:\n    path: design\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert ci_cli.run_ci(["folders"]) == 0
    assert capsys.readouterr().out.split() == ["design"]
    assert ci_cli.run_ci(["tag", "refs/tags/SN-PR-001/v2.1.0"]) == 0
    assert capsys.readouterr().out.split() == ["number=SN-PR-001", "version=2.1.0"]
    assert ci_cli.run_ci(["tag", "v0.2.0"]) == 1


def test_ci_page_finds_a_document_by_number(tmp_path, monkeypatch, capsys):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "pump.md").write_text(
        "---\ntitle: Pump\ndocument_number: SN-1\n---\n\n# Pump\n", encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)
    assert ci_cli.run_ci(["page", "SN-1"]) == 0
    assert capsys.readouterr().out.strip() == "docs/pump.md"
    assert ci_cli.run_ci(["page", "SN-9"]) == 1


def test_review_due_lists_late_and_soon_and_leaves_out_closed_and_later(tmp_path, monkeypatch):
    def page(name, due, status="Approved"):
        text = (
            f"---\ntitle: {name}\ndocument_number: SN-{name}\nstatus: {status}\nowner: alice\nreview_due: {due}\n---\n"
        )
        (tmp_path / f"{name}.md").write_text(text + f"\n# {name}\n", encoding="utf-8")

    page("late", "2026-11-01")
    page("soon", "2026-12-20")
    page("later", "2027-06-01")
    page("gone", "2026-11-01", status="Withdrawn")
    monkeypatch.chdir(tmp_path)
    text = ci_cli.due_markdown(tmp_path, 14, today=datetime.date(2026, 12, 13))
    lines = text.splitlines()[2:]
    assert [line.split("|")[1].strip() for line in lines] == ["SN-late", "SN-soon"]
    assert "(overdue)" in lines[0] and "(overdue)" not in lines[1]
    assert ci_cli.due_markdown(tmp_path, 0, today=datetime.date(2026, 10, 1)) == ""


# --- the webhook relay ------------------------------------------------------------------------------------------------


def sign(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def test_a_signature_must_match_the_secret():
    body = b'{"ref": "refs/heads/main"}'
    assert webhook.signed("s3cret", body, sign("s3cret", body))
    assert not webhook.signed("s3cret", body, sign("other", body))
    assert not webhook.signed("", body, sign("", body))  # no secret: every delivery is refused
    assert not webhook.signed("s3cret", body, None)


def test_a_push_is_for_the_worktrees_of_that_repository_and_branch(tmp_path):
    main, change, other = tmp_path / "main", tmp_path / "change", tmp_path / "other"
    for folder, branch in ((main, "main"), (change, "docs/x"), (other, "main")):
        folder.mkdir()
        run("init", "-q", "-b", branch, cwd=folder)
        first_commit(folder)
    remotes = {main: ("Acme", "Docs"), change: ("acme", "docs"), other: ("acme", "elsewhere")}
    payload = {"ref": "refs/heads/main", "repository": {"full_name": "acme/docs"}}
    assert webhook.pushed("push", payload, [main, change, other], remotes.get) == [main]
    assert webhook.pushed("push", {**payload, "ref": "refs/tags/x/v1.0.0"}, [main], remotes.get) == []
    assert webhook.pushed("issues", payload, [main], remotes.get) == []


def test_the_webhook_route_refuses_a_bad_signature_and_marks_the_pushed_worktree_due(tmp_path, monkeypatch):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from techwright.web.app import Settings, create_app
    from techwright.web.jobs import JobManager

    project = tmp_path / "ws" / "demo"
    (project / "docs").mkdir(parents=True)
    (project / "docs" / "a.md").write_text("# A\n", encoding="utf-8")
    run("init", "-q", "-b", "main", cwd=project)
    first_commit(project)
    run("remote", "add", "origin", "https://github.com/acme/docs.git", cwd=project)
    settings = Settings(root=tmp_path / "ws", git_loop=False, webhook_secret="s3cret")
    app = create_app(settings, JobManager(1, timeout=60))
    body = json.dumps({"ref": "refs/heads/main", "repository": {"full_name": "acme/docs"}}).encode()
    with TestClient(app) as client:
        app.state.saver.polled[project.resolve()] = 1e12  # pulled just now
        refused = client.post(webhook.PATH, content=body, headers={"X-GitHub-Event": "push",
                                                                   "X-Hub-Signature-256": sign("wrong", body)})  # fmt: skip
        assert refused.status_code == 401
        done = client.post(webhook.PATH, content=body, headers={"X-GitHub-Event": "push",
                                                                "X-Hub-Signature-256": sign("s3cret", body)})  # fmt: skip
        assert done.status_code == 200 and done.json() == {"pulling": ["demo"]}
        assert project.resolve() not in app.state.saver.polled  # pulled at the next tick
