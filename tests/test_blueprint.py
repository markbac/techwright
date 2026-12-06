"""Blueprints: the format, its lint rules, the coverage page, techwright init --blueprint and the shipped ones."""

from __future__ import annotations

import datetime

import pytest

from techwright import blueprint
from techwright.config import ConfigError, load_config, parse_config
from techwright.generators.builtin import coverage
from techwright.init import Choices, make_project
from techwright.lint.linter import DocLinter
from techwright.lint.structure import StructureRuleError, check_file, parse_rules


def issues(root, name):
    config = load_config(root / "techwright.yml")
    found = DocLinter(config=config.lint).lint_text((root / name).read_text(encoding="utf-8"), root / name)
    return sorted((i.rule, i.line, i.message) for i in found if i.category == "Structure")


def test_front_matter_and_required_headings_rules(tmp_path):
    rules = parse_rules([
        {"id": "fm", "type": "front-matter", "fields": {"status": {"required": True, "values": ["draft", "done"]},
                                                         "due": {"pattern": r"^\d{4}-\d{2}-\d{2}$"}}},
        {"id": "hd", "type": "required-headings", "headings": ["Before you start", "Steps"], "page_types": ["how-to"]},
    ])  # fmt: skip
    page = tmp_path / "a.md"
    text = "---\ntype: how-to\nstatus: drafty\ndue: soon\n---\n# A\n\n## Steps\n\n## Before *you* start\n"
    found = [(i.rule, i.line, i.message) for i in check_file(page, text, rules)]
    assert found == [
        ("fm", 3, "status is 'drafty': it may be draft, done"),
        ("fm", 4, r"due is 'soon', which does not match ^\d{4}-\d{2}-\d{2}$"),
        ("hd", 8, "'Steps' should come after 'Before you start'"),
    ]
    other = "---\ntype: tutorial\n---\n# A\n"  # not a how-to: only the front matter rule
    assert [i.message for i in check_file(page, other, rules)] == [
        "the front matter needs 'status': one of draft, done"
    ]
    with pytest.raises(StructureRuleError, match="headings must be a list"):
        parse_rules([{"id": "x", "type": "required-headings", "headings": "Steps"}])


def test_a_blueprint_checks_the_pages_of_its_space_only(tmp_path):
    root = tmp_path / "proj"
    (root / "guide" / "how-to").mkdir(parents=True)
    (root / "techwright.yml").write_text("spaces:\n  guide:\n    path: guide\n    blueprint: diataxis\n")
    (root / "guide" / "how-to" / "install.md").write_text("---\ntype: tutorial\nstatus: done\n---\n# Install\n")
    (root / "notes.md").write_text("---\ntype: anything\n---\n# Notes\n")
    assert issues(root, "guide/how-to/install.md") == [
        ("diataxis/how-to/folder", 2, "type is 'tutorial': it may be how-to"),
        ("diataxis/schema", 3, "status is 'done': it may be draft, stub, review, published"),
        ("diataxis/tutorial/headings", 1, "the page needs a heading 'Steps'"),
        ("diataxis/tutorial/headings", 1, "the page needs a heading 'What you will build'"),
        ("diataxis/tutorial/outcome", 1,
         "a tutorial says what the reader will have at the end: text under 'What you will build', or "
         "'By the end, you will have ...'"),
    ]  # fmt: skip
    assert issues(root, "notes.md") == []  # outside the space
    with pytest.raises(ConfigError, match="no blueprint 'nope'"):
        parse_config({"blueprint": "nope"}, root)


def test_a_page_of_a_type_comes_from_its_template_without_its_notes(tmp_path):
    used = blueprint.load("diataxis", tmp_path)
    path, text = used.new_page("how-to", "Install on Windows", "Ann", datetime.date(2027, 1, 2))
    assert path == "how-to/install-on-windows.md"
    assert text.startswith("---\ntitle: Install on Windows\ntype: how-to\n") and "owner: Ann" in text
    assert "Diátaxis" not in text and "<!--" not in text  # the guidance and attribution stay in the template
    assert blueprint.render("{{date}} {{nope}}", {}, datetime.date(2027, 1, 2)) == "2027-01-02 {{nope}}"
    with pytest.raises(blueprint.BlueprintError, match="no page type 'faq'"):
        used.new_page("faq", "X")


def test_a_blueprint_of_ones_own_is_checked(tmp_path):
    folder = tmp_path / "ours"
    folder.mkdir()
    (folder / "blueprint.yml").write_text("types:\n  note:\n    templat: x.md\n")
    with pytest.raises(blueprint.BlueprintError, match="unknown key 'templat'"):
        blueprint.load("./ours", tmp_path)
    (folder / "blueprint.yml").write_text("types:\n  note:\n    headings: [Summary]\nviews:\n  coverage: {by: type}\n")
    used = blueprint.load("./ours", tmp_path)
    assert list(used.types) == ["note"] and used.coverage == {"output": "coverage.md", "by": "type"}


def test_the_coverage_page_shows_topics_by_type_and_chapters(tmp_path):
    root = tmp_path / "proj"
    (root / "how-to").mkdir(parents=True)
    (root / "techwright.yml").write_text("blueprint: diataxis\n")
    words = " ".join(["word"] * 40)
    (root / "how-to" / "install.md").write_text(
        f"---\ntitle: Install\ntype: how-to\ntopic: Setup\n---\n# I\n\n{words}\n"
    )
    (root / "tutorial.md").write_text("---\ntype: tutorial\ntopic: Setup\n---\n# First steps\n\nA few words.\n")
    (root / "ref.md").write_text("---\ntype: reference\ntopic: Pumps\n---\n# Pump settings\n\n<!-- todo -->\n")
    config = load_config(root / "techwright.yml")
    spec = next(s for s in config.generators if s.type == "coverage")  # from the blueprint's views
    assert spec.output == (root / "coverage.md").resolve()
    page = coverage(spec, config)
    assert "2 topics by 4 page types, with 5 gaps (—)." in page
    assert "| Setup | [First steps](tutorial.md) (stub) | [Install](how-to/install.md) | — | — |" in page
    assert "| Pumps | — | — | [Pump settings](ref.md) (empty) | — |" in page
    chapters = spec.__class__("c", "coverage", root / "c.md",
                              {"by": "chapters", "chapters": ["tutorial.md", "gone.md"]})  # fmt: skip
    assert "2 chapters: 1 stub, 1 missing." in coverage(chapters, config)


def test_init_with_a_blueprint(tmp_path):
    folder = tmp_path / "notes"
    folder.mkdir()
    written = make_project(folder, Choices("My notes", blueprint="para"))
    assert (folder / "projects").is_dir() and (folder / "archive").is_dir()
    assert (folder / "index.md").read_text().startswith("# My notes\n")
    assert "\nblueprint: para\n" in (folder / "techwright.yml").read_text()
    assert folder / "techwright.yml" in written
    assert load_config(folder / "techwright.yml").blueprints[folder.resolve()].name == "para"


def test_the_shipped_blueprints_load_and_carry_their_licences():
    assert blueprint.shipped() == ["arc42", "diataxis", "johnny-decimal", "para", "requirements"]
    for name in blueprint.shipped():
        used = blueprint.load(name, blueprint.SHIPPED)
        assert (used.folder / "LICENSE").is_file() and used.licence
    assert "CC BY-SA 4.0" in (blueprint.SHIPPED / "diataxis" / "LICENSE").read_text(encoding="utf-8")
    assert "Daniele Procida" in (blueprint.SHIPPED / "diataxis" / "LICENSE").read_text(encoding="utf-8")
    arc42 = (blueprint.SHIPPED / "arc42" / "LICENSE").read_text(encoding="utf-8")
    assert "CC BY-SA 4.0" in arc42 and "Hruschka" in arc42 and "Starke" in arc42


def test_content_rules_look_for_steps_long_paragraphs_and_a_stated_outcome(tmp_path):
    rules = parse_rules([
        {"id": "steps", "type": "content", "steps": "required"},
        {"id": "none", "type": "content", "steps": "forbidden", "page_types": ["explanation"]},
        {"id": "short", "type": "content", "max_paragraph_words": 5},
        {"id": "says", "type": "content", "required_pattern": "(?i)you will"},
    ])  # fmt: skip
    page = tmp_path / "a.md"
    text = "---\ntype: explanation\n---\n# A\n\nOne two three four five six.\n\n- a list is not prose of six words\n\n1. Do it\n"
    found = sorted((i.rule, i.line) for i in check_file(page, text, rules))
    assert found == [("none", 10), ("says", 1), ("short", 6)]
    assert "a paragraph of 6 words" in next(i.message for i in check_file(page, text, rules) if i.rule == "short")
    plain = "# B\n\n## What you will build\n\nA pump.\n"  # a heading that matches, with text under it, will do
    assert [i.rule for i in check_file(page, plain, rules)] == ["steps"]
    with pytest.raises(StructureRuleError, match="steps, max_paragraph_words or required_pattern"):
        parse_rules([{"id": "x", "type": "content"}])
    with pytest.raises(StructureRuleError, match="steps"):
        parse_rules([{"id": "x", "type": "content", "steps": "maybe"}])


def test_a_unique_rule_finds_a_value_given_to_two_pages(tmp_path):
    (tmp_path / "techwright.yml").write_text("project:\n  name: R\n")
    (tmp_path / "a.md").write_text("---\nid: FR-001\n---\n# A\n")
    (tmp_path / "b.md").write_text("---\nid: [FR-001, FR-002]\n---\n# B\n")
    (tmp_path / "c.md").write_text("---\nid: FR-003\n---\n# C\n")
    rules = parse_rules([{"id": "u", "type": "unique", "field": "id"}])
    found = [(i.line, i.message) for i in check_file(tmp_path / "a.md", (tmp_path / "a.md").read_text(), rules)]
    assert found == [(2, "id 'FR-001' is also given to b.md")]
    assert check_file(tmp_path / "c.md", (tmp_path / "c.md").read_text(), rules) == []
    with pytest.raises(StructureRuleError, match="field"):
        parse_rules([{"id": "u", "type": "unique"}])


def test_a_blueprints_generators_are_placed_in_its_space(tmp_path):
    root = tmp_path / "proj"
    (root / "arch").mkdir(parents=True)
    (root / "techwright.yml").write_text(
        "spaces:\n  arch:\n    path: arch\n    blueprint: arc42\n"
        "content:\n  generators:\n    - name: mine\n      type: glossary\n      output: arch/generated/glossary.md\n"
    )
    config = load_config(root / "techwright.yml")
    made = {s.name: (s.type, s.output.relative_to(root.resolve()).as_posix(), s.options.get("source"))
            for s in config.generators}  # fmt: skip
    assert made["arch-context"] == ("c4", "arch/generated/context.md", "arch/model/workspace.dsl")
    assert made["arch-decisions"] == ("adr-index", "arch/generated/decisions.md", "arch/decisions")
    assert made["coverage-arch"][1] == "arch/coverage.md"
    assert "arch-glossary" not in made and made["mine"][1] == "arch/generated/glossary.md"  # techwright.yml's own
    with pytest.raises(ConfigError, match=r"unknown key 'nope' in blueprint \(\./ours\): views\.generators\[0\]"):
        parse_config({"blueprint": "./ours"},
                     _own(root, "views:\n  generators:\n    - {type: glossary, output: x.md, nope: 1}\n"))  # fmt: skip


def _own(root, text):
    (root / "ours").mkdir(exist_ok=True)
    (root / "ours" / "blueprint.yml").write_text(text)
    return root


def test_the_c4_generator_writes_one_page_for_a_chapter_to_include(tmp_path):
    import shutil
    from pathlib import Path

    from techwright.generators.builtin import c4

    shutil.copy(Path(__file__).parent / "fixtures" / "c4" / "workspace.json", tmp_path / "workspace.json")
    config = parse_config({"content": {"generators": [
        {"name": "ctx", "type": "c4", "output": "gen/ctx.md", "source": "workspace.json",
         "levels": ["context", "deployment"], "diagrams": "none", "heading_offset": 1},
    ]}}, tmp_path)  # fmt: skip
    page = c4(config.generators[0], config)
    assert page.startswith("<!-- Generated by techwright from ../workspace.json.")
    assert page.count("Generated by") == 1 and "\n---\n" not in page  # no front matter to land mid-chapter
    assert "\n## Big Bank plc\n" in page and "\n## Deployment\n" in page
    with pytest.raises(ConfigError, match="needs source"):
        parse_config({"content": {"generators": [{"name": "c", "type": "c4", "output": "c.md"}]}}, tmp_path)


def test_requirements_are_traced_with_their_fields_elements_and_tests(tmp_path):
    from techwright.generators.builtin import requirements

    (tmp_path / "reqs").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "reqs" / "orders.md").write_text(
        "---\nid: FR-001\nstatus: approved\nchapter: '5'\n---\n# Orders\n\nMet by [[c4:Shop/Orders]].\n"
    )
    (tmp_path / "reqs" / "speed.md").write_text("---\nid: QR-001\nstatus: proposed\n---\n# Speed\n\nSee FR-001.\n")
    (tmp_path / "tests" / "test_orders.py").write_text("def test_orders():  # FR-001\n    pass\n")
    config = parse_config({"content": {"generators": [
        {"name": "t", "type": "requirements", "output": "reqs/trace.md", "sources": ["reqs/*.md"],
         "fields": ["status", "chapter", "elements"], "tests": ["tests/**/*.py"]},
    ]}}, tmp_path)  # fmt: skip
    page = requirements(config.generators[0], config)
    assert "2 requirements: 1 approved, 1 proposed. 1 with no test: QR-001." in page
    assert "| Requirement | Defined | Status | Chapter | Elements | Referred to | Tests |" in page
    assert ("| FR-001 | [orders.md:2](orders.md) | approved | 5 | Shop/Orders | [speed.md:7](speed.md) "
            "| [test_orders.py:1](../tests/test_orders.py) |") in page  # fmt: skip
    assert "| QR-001 | [speed.md:2](speed.md) | proposed |  |  | none | none |" in page


@pytest.mark.parametrize("name", ["arc42", "requirements", "johnny-decimal"])
def test_a_new_space_of_a_shipped_blueprint_lints_clean(tmp_path, name):
    from techwright import wiki

    folder = tmp_path / "p"
    folder.mkdir()
    make_project(folder, Choices("Shop", blueprint=name))
    config = load_config(folder / "techwright.yml")
    linter = DocLinter(config=config.lint)
    found = [
        (f.relative_to(folder).as_posix(), i.rule, i.message)
        for f in wiki.markdown_files(folder)
        for i in linter.lint_text(f.read_text(encoding="utf-8"), f)
        if i.category in ("Structure", "Directive")
    ]
    assert found == []  # the chapters include what the generators write, which is not missing before they run
