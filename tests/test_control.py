"""Document control: the control setting, its lint rules, the register, and the server's review reminders."""

from __future__ import annotations

import datetime
import json

import pytest
import yaml

from techwright import control
from techwright.config import ConfigError, load_config
from techwright.generators import run_generators
from techwright.hub.notify import Notifier
from techwright.hub.reminders import remind, scan
from techwright.hub.store import Store
from techwright.lint.linter import DocLinter
from techwright.markdown import parse, read_metadata
from techwright.register_cli import run_register

TODAY = datetime.date(2027, 3, 1)


def page(**fields) -> str:
    front = yaml.safe_dump(fields, sort_keys=False) if fields else ""
    return f"---\n{front}---\n# {fields.get('title', 'Page')}\n\nText.\n"


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "docs-repo"
    (root / "team").mkdir(parents=True)
    (root / "notes").mkdir()
    (root / "techwright.yml").write_text(
        "project:\n  name: Docs\ncontrol: light\nspaces:\n"
        "  team:\n    path: team\n    control: controlled\n"
        "  notes:\n    path: notes\n    control: none\n"
        "content:\n  generators:\n    - type: register\n      output: team/register.md\n      source: team\n",
        encoding="utf-8",
    )
    (root / "doc-numbers.yml").write_text(
        "prefix: DOC\ndocuments:\n  - {number: DOC-001, title: Plan, file: team/plan.md}\n", encoding="utf-8"
    )
    return root


def lint(root, *paths):
    config = load_config(root / "techwright.yml")
    report = DocLinter(config=config.lint, engine="builtin").lint_paths([root / p for p in paths])
    return [(i.file.name, i.rule, i.message) for i in report.issues if i.rule in ("DOC015", "DOC016", "DOC017")]


# --- front matter and settings ----------------------------------------------------------------------


def test_document_number_is_the_one_name_and_document_id_still_reads():
    for key in ("document_number", "document_id", "document-number", "id"):
        assert read_metadata(parse(f"---\n{key}: TN-7\n---\n# T\n")).document_number == "TN-7"


def test_control_is_set_for_the_project_and_per_space(project):
    config = load_config(project / "techwright.yml")
    levels = {path.name: level for path, level in config.lint.control.items()}
    assert levels == {"docs-repo": "light", "team": "controlled", "notes": "none"}
    assert control.level_of(project / "team" / "x.md", config.lint.control) == "controlled"
    assert control.level_of(project / "notes" / "deep" / "x.md", config.lint.control) == "none"
    assert control.level_of(project / "other.md", config.lint.control) == "light"


def test_an_unknown_level_is_refused(tmp_path):
    (tmp_path / "techwright.yml").write_text("control: strict\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="control must be one of none, light, controlled"):
        load_config(tmp_path / "techwright.yml")


# --- the checks of a page --------------------------------------------------------------------------------


def check(text, level, tmp_path):
    path = tmp_path / "p.md"
    path.write_text(text, encoding="utf-8")
    return [f.message for f in control.check_page(control.read(path), level, TODAY)]


def test_light_needs_an_owner_and_a_status_from_the_list(tmp_path):
    assert check(page(title="A"), "light", tmp_path) == [
        "No owner: under light document control a page names its owner",
        "No status: set one of Draft, In review, Approved, Superseded, Withdrawn",
    ]
    assert check(page(owner="ann", status="in review"), "light", tmp_path) == []  # any case
    assert check(page(owner="ann", status="Done"), "light", tmp_path) == [
        "Status 'Done' is not one of Draft, In review, Approved, Superseded, Withdrawn"
    ]
    assert check(page(title="A"), "none", tmp_path) == []
    assert check(page(control="none"), "controlled", tmp_path) == []  # a page may opt out


def test_a_review_date_that_has_passed_is_reported_unless_the_document_is_closed(tmp_path):
    late = page(owner="ann", status="Approved", review_due="2027-02-27")
    assert check(late, "light", tmp_path) == ["Review was due on 2027-02-27 (2 days ago)"]
    assert check(page(owner="ann", status="Withdrawn", review_due="2027-02-27"), "light", tmp_path) == []
    assert check(page(owner="ann", status="Draft", review_due="soon"), "light", tmp_path) == [
        "review_due 'soon' is not a date (YYYY-MM-DD)"
    ]


def test_controlled_also_needs_a_number_approvers_a_review_date_and_a_semantic_version(tmp_path):
    assert check(page(owner="ann", status="Draft", version="1.2"), "controlled", tmp_path) == [
        "No document_number: a controlled document has one from doc-numbers.yml",
        "No approvers: a controlled document names who may approve it",
        "No review_due: a controlled document has a date for its next review",
        "Version '1.2' is not MAJOR.MINOR.PATCH, such as 1.2.0",
    ]
    full = page(owner="ann", status="Superseded", version="1.2.0", document_number="DOC-1", approvers=["bob"],
                review_due="2028-01-01")  # fmt: skip
    assert check(full, "controlled", tmp_path) == ["Superseded, but superseded_by does not say by what"]


# --- lint ------------------------------------------------------------------------------------------------


def test_lint_reports_by_the_level_of_the_folder_and_skips_generated_pages(project):
    (project / "team" / "plan.md").write_text(page(title="Plan", owner="ann", status="Draft"), encoding="utf-8")
    (project / "team" / "register.md").write_text("# Document register\n", encoding="utf-8")
    (project / "notes" / "idea.md").write_text("# Idea\n", encoding="utf-8")
    (project / "readme.md").write_text(page(title="Read me", status="Draft"), encoding="utf-8")
    found = lint(project, "team", "notes", "readme.md")
    assert ("readme.md", "DOC015", "No owner: under light document control a page names its owner") in found
    assert {name for name, *_ in found} == {"plan.md", "readme.md"}
    assert sum(1 for name, rule, _ in found if name == "plan.md" and rule == "DOC015") == 3


def test_lint_reports_a_number_the_register_lacks_and_one_on_two_pages(project):
    good = dict(owner="ann", status="Draft", approvers="bob", review_due="2099-01-01")
    (project / "team" / "plan.md").write_text(page(title="Plan", document_number="DOC-001", **good), encoding="utf-8")
    (project / "team" / "copy.md").write_text(page(title="Copy", document_number="DOC-001", **good), encoding="utf-8")
    (project / "team" / "spec.md").write_text(page(title="Spec", document_number="DOC-002", **good), encoding="utf-8")
    found = lint(project, "team")
    assert (
        "spec.md",
        "DOC017",
        "Document number DOC-002 is not in doc-numbers.yml: run `techwright register --add`",
    ) in found
    assert ("copy.md", "DOC017", "Document number DOC-001 is also used by plan.md") in found
    assert ("plan.md", "DOC017", "Document number DOC-001 is also used by copy.md") in found
    config = load_config(project / "techwright.yml")
    report = DocLinter(config=config.lint, engine="builtin").lint_paths([project / "team"])
    assert {i.severity for i in report.issues if "also used" in i.message} == {"error"}


# --- the register ----------------------------------------------------------------------------------------


def test_the_register_generator_lists_numbered_documents_and_problems(project):
    (project / "team" / "plan.md").write_text(
        page(title="Plan", document_number="DOC-001", version="1.0.0", status="approved", owner="ann",
             review_due="2020-01-01"), encoding="utf-8")  # fmt: skip
    (project / "team" / "spec.md").write_text(page(title="Spec", document_number="DOC-002"), encoding="utf-8")
    (project / "team" / "loose.md").write_text(page(title="Loose"), encoding="utf-8")
    run_generators(load_config(project / "techwright.yml"))
    text = (project / "team" / "register.md").read_text(encoding="utf-8")
    assert "| DOC-001 | [Plan](plan.md) | 1.0.0 | Approved | ann | 2020-01-01 (overdue) |" in text
    assert "| DOC-002 | [Spec](spec.md) |" in text
    assert "Loose" not in text
    assert "- [spec.md](spec.md): DOC-002 is not in doc-numbers.yml" in text


def test_techwright_register_checks_and_adds(project, capsys):
    (project / "team" / "spec.md").write_text(page(title="Spec", document_number="DOC-002"), encoding="utf-8")
    assert run_register([str(project), "--format", "json"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert [p["message"] for p in out["problems"]] == [
        "DOC-002 is not in doc-numbers.yml",
        "doc-numbers.yml lists team/plan.md for DOC-001, which is not there",
    ]
    assert run_register([str(project), "--add", "-q"]) == 1  # the missing plan.md is still a problem
    assert "DOC-002" in (project / "doc-numbers.yml").read_text(encoding="utf-8")
    (project / "team" / "plan.md").write_text(page(title="Plan", document_number="DOC-001"), encoding="utf-8")
    capsys.readouterr()
    assert run_register([str(project)]) == 0
    assert "2 numbered document(s), 0 problem(s)" in capsys.readouterr().out


def test_register_add_makes_the_register_when_there_is_none(tmp_path, capsys):
    (tmp_path / ".git").mkdir()
    (tmp_path / "a.md").write_text(page(title="A", document_number="TN-004"), encoding="utf-8")
    assert run_register([str(tmp_path), "--add"]) == 0
    data = yaml.safe_load((tmp_path / "doc-numbers.yml").read_text(encoding="utf-8"))
    assert data["documents"] == [{"number": "TN-004", "title": "A", "file": "a.md"}]


# --- the server's reminders ------------------------------------------------------------------------------


@pytest.fixture
def workspace(tmp_path):
    for name, number in (("alpha", "DOC-001"), ("beta", "DOC-001")):
        folder = tmp_path / name
        folder.mkdir()
        (folder / "techwright.yml").write_text("control: light\n", encoding="utf-8")
        (folder / "plan.md").write_text(
            page(title=f"{name} plan", document_number=number, owner="Ann Example", status="Approved",
                 review_due="2027-03-10"), encoding="utf-8")  # fmt: skip
    (tmp_path / "beta" / "old.md").write_text(
        page(title="Old", owner="ann", status="Withdrawn", review_due="2020-01-01"), encoding="utf-8"
    )
    (tmp_path / "gamma").mkdir()  # no techwright.yml: not read
    return tmp_path


def test_the_scan_finds_reviews_due_soon_and_numbers_in_two_projects(workspace):
    found = scan(workspace, TODAY)
    assert sorted((project, p.title) for project, p in found.due) == [("alpha", "alpha plan"), ("beta", "beta plan")]
    assert found.clashes == {"DOC-001": ["alpha", "beta"]}
    assert scan(workspace, TODAY, ahead=3).due == []


def test_owners_and_admins_are_told_once(workspace):
    store = Store(workspace / ".hub.sqlite")
    ann = store.add_user("ann", "Ann Example", "ann@example.com")
    admin = store.add_user("root", "Root", "root@example.com", admin=True)
    notifier = Notifier(store, send=lambda url, message: None)
    remind(workspace, store, notifier, TODAY)
    remind(workspace, store, notifier, TODAY)
    told = [(n["kind"], n["text"], n["link"]) for n in store.notifications(ann.id)]
    assert sorted(told) == [
        ("review", "Review of alpha plan (DOC-001) is due on 2027-03-10", "/#alpha/plan.md"),
        ("review", "Review of beta plan (DOC-001) is due on 2027-03-10", "/#beta/plan.md"),
    ]
    assert [n["text"] for n in store.notifications(admin.id)] == [
        "Document number DOC-001 is used in alpha and beta: give one of them another number"
    ]


def test_under_control_a_blueprint_s_statuses_give_way_to_document_control(tmp_path):
    # The Diátaxis statuses are draft, stub, review and published; document control's are Draft, In review, ...
    # A space with both checks its status once, by document control's list.
    text = page(title="Pumps", type="tutorial", topic="pumps", owner="ann", status="In review")
    text = text.replace(
        "Text.", "## What you will build\n\nBy the end, you will have a pump.\n\n## Steps\n\n1. Fit it."
    )
    for name, level in (("guide", "light"), ("plain", "none")):
        (tmp_path / name / "tutorials").mkdir(parents=True)
        (tmp_path / name / "tutorials" / "pumps.md").write_text(text, encoding="utf-8")
    (tmp_path / "techwright.yml").write_text(
        "project:\n  name: Docs\nspaces:\n"
        "  guide:\n    path: guide\n    blueprint: diataxis\n    control: light\n"
        "  plain:\n    path: plain\n    blueprint: diataxis\n    control: none\n",
        encoding="utf-8",
    )
    config = load_config(tmp_path / "techwright.yml")
    report = DocLinter(config=config.lint, engine="builtin").lint_paths([tmp_path / "guide", tmp_path / "plain"])
    status = [(i.file.parent.parent.name, i.message) for i in report.issues if "status" in i.message.lower()]
    assert status == [("plain", status[0][1])] and "In review" in status[0][1]  # only the blueprint's own list
