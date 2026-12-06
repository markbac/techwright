"""Johnny.Decimal numbering: categories, the next ID, the register, techwright new --page and the web editor."""

from __future__ import annotations

import datetime

import pytest
import yaml

from techwright import blueprint, johnny
from techwright.init import Choices, make_project
from techwright.new import run_new

DAY = datetime.date(2027, 1, 2)


@pytest.fixture
def space(tmp_path):
    folder = tmp_path / "notes"
    folder.mkdir()
    (folder / ".git").mkdir()  # the register goes at the top of the repository
    make_project(folder, Choices("Notes", blueprint="johnny-decimal"))
    return folder


def test_the_category_and_its_next_id(tmp_path):
    category = tmp_path / "10-19 Finance" / "11 Contracts"
    category.mkdir(parents=True)
    (category / "11.07 Lease.md").write_text("# Lease\n")
    (category / "notes.md").write_text("# Not numbered\n")
    assert johnny.category_of(category / "11.07 Lease.md", tmp_path) == (category, "11")
    assert johnny.next_id(category, "11", ["11.09", "12.30"]) == "11.10"  # the register's, of this category only
    assert johnny.next_id(category, "11", []) == "11.08"  # else its files'
    assert johnny.file_name("11.08", 'Rent: "2027"?') == "11.08 Rent 2027.md"
    with pytest.raises(johnny.NumberingError, match="used all its IDs"):
        johnny.next_id(category, "11", ["11.99"])
    with pytest.raises(johnny.NumberingError, match="Choose a category"):
        johnny.category_of(tmp_path / "10-19 Finance", tmp_path)
    wrong = tmp_path / "10-19 Finance" / "21 Travel"
    wrong.mkdir()
    with pytest.raises(johnny.NumberingError, match="whose categories are 10 to 19"):
        johnny.category_of(wrong, tmp_path)


def test_a_new_page_takes_the_next_id_and_the_register_keeps_it(space):
    used = blueprint.load("johnny-decimal", space)
    category = space / "10-19 Example area" / "11 Example category"
    path, text = used.new_page("note", "Office lease", "Ann", DAY, space=space, at=category)
    assert path == "10-19 Example area/11 Example category/11.02 Office lease.md"  # 11.01 is the skeleton's
    assert text.startswith('---\nid: "11.02"\ntype: note\ntitle: Office lease\n') and "# 11.02 Office lease" in text
    # the ID is taken once given, though the page is not written yet: the next is 11.03
    assert used.new_page("note", "Rent", space=space, at=category)[0].endswith("/11.03 Rent.md")
    register = yaml.safe_load((space / "doc-numbers.yml").read_text(encoding="utf-8"))
    assert register["documents"] == [] and [e["number"] for e in register["ids"]] == ["11.02", "11.03"]
    with pytest.raises(blueprint.BlueprintError, match="Choose a category"):
        used.new_page("note", "Loose", space=space, at=space)
    with pytest.raises(blueprint.BlueprintError, match="say which space"):
        used.new_page("note", "Nowhere")


def test_new_page_on_the_command_line(space, monkeypatch, capsys):
    category = space / "10-19 Example area" / "11 Example category"
    monkeypatch.chdir(category)
    assert run_new(["--page", "--title", "Insurance", "--author", "Ann", "-y"]) == 0  # the first type, note
    assert "11.02 Insurance.md" in capsys.readouterr().out
    assert 'id: "11.02"' in (category / "11.02 Insurance.md").read_text(encoding="utf-8")
    monkeypatch.chdir(space)
    assert run_new(["--page", "note", "--title", "Loose", "-y"]) == 1
    assert "Choose a category" in capsys.readouterr().err


def test_the_ids_of_a_space_are_unique_and_shown_by_its_index(space):
    from techwright import query
    from techwright.config import load_config
    from techwright.lint.linter import DocLinter

    category = space / "10-19 Example area" / "11 Example category"
    (category / "11.02 Copy.md").write_text('---\nid: "11.01"\ntype: note\n---\n# Copy\n', encoding="utf-8")
    config = load_config(space / "techwright.yml")
    page = category / "11.02 Copy.md"
    found = DocLinter(config=config.lint).lint_text(page.read_text(encoding="utf-8"), page)
    assert [(i.rule, i.line) for i in found if i.category == "Structure"] == [("johnny-decimal/unique-id", 2)]
    index = query.expand((space / "index.md").read_text(encoding="utf-8"), space / "index.md")
    assert "| 11.01 | [[10-19 Example area/11 Example category/11.01 Read me first\\|Read me first]] |" in index


def test_the_web_editor_numbers_a_new_page(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from techwright.web.app import Settings, create_app
    from techwright.web.jobs import JobManager

    workspace = tmp_path / "ws"
    demo = workspace / "demo"
    demo.mkdir(parents=True)
    make_project(demo, Choices("Demo", blueprint="johnny-decimal"))
    with TestClient(create_app(Settings(root=workspace, git_loop=False), JobManager(1))) as client:
        client.app.state.index.refresh()
        body = {"path": "demo/10-19 Example area/11 Example category", "type": "note", "title": "Lease"}
        made = client.post("/api/pages/typed", json=body).json()
        assert made == {"path": "demo/10-19 Example area/11 Example category/11.02 Lease.md"}
        assert "11.02" in (demo / "doc-numbers.yml").read_text(encoding="utf-8")
        loose = client.post("/api/pages/typed", json={"path": "demo", "type": "note", "title": "Loose"})
        assert loose.status_code == 400 and "Choose a category" in loose.text
