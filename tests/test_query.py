"""The ```query fence: its language, what it finds, its table, and its place in lint and the outputs."""

from __future__ import annotations

import datetime

import pytest

from techwright import query
from techwright.config import Source, load_config
from techwright.lint.linter import DocLinter
from techwright.pandoc.source import join_sources

TODAY = datetime.date(2027, 3, 1)


@pytest.fixture
def space(tmp_path):
    root = tmp_path / "space"
    (root / "how-to").mkdir(parents=True)
    (root / "techwright.yml").write_text("project:\n  name: Space\n", encoding="utf-8")
    pages = {
        "how-to/install.md": "---\ntitle: Install\ntype: how-to\nstatus: Approved\nreview_due: 2027-02-01\n"
                             "tags: [setup, windows]\n---\n# Install\n\n- [ ] check the proxy due:2027-03-05\n",
        "how-to/upgrade.md": "---\ntitle: Upgrade\ntype: how-to\nstatus: draft\nreview_due: 2027-04-01\n---\n"
                             "# Upgrade\n\n- [x] write it\n- [ ] test it due:2027-02-20\n",
        "how-to/remove.md": "---\ntitle: Remove | uninstall\ntype: how-to\n---\n# Remove\n",
        "concepts.md": "---\ntype: explanation\nweight: 2\n---\n# Concepts\n\n```\n- [ ] not a task, in code\n```\n",
    }  # fmt: skip
    for name, text in pages.items():
        (root / name).write_text(text, encoding="utf-8")
    return root


def found(root, text, page="index.md"):
    return [r.get("title") or r.get("text") for r in query.run(query.parse(text), root / page, TODAY)]


def test_the_language_is_parsed_and_its_mistakes_named():
    q = query.parse('# the open how-tos\npages from "how-to" where type = "how-to" and not (status in ["a", "b"] '
                    "or weight >= 2) order by review_due desc, title limit 5 show title, status")  # fmt: skip
    assert (q.source, q.folder, q.limit, q.order) == ("pages", "how-to", 5, [("review_due", True), ("title", False)])
    assert q.columns == ["title", "status"] and query.parse("tasks").columns == ["text", "due", "page"]
    for text, message in [
        ("", "empty"),
        ("notes where x", "not 'notes'"),
        ("pages where", "a field or a value"),
        ("pages where type = ", "the end"),
        ("pages limit many", "a number"),
        ("pages where (a = 1", r"\)"),
        ("pages show", "a field to show"),
    ]:
        with pytest.raises(query.QueryError, match=message):
            query.parse(text)


def test_pages_and_tasks_are_found_filtered_and_ordered(space):
    assert found(space, 'pages where type = "HOW-TO" order by title') == ["Install", "Remove | uninstall", "Upgrade"]
    # a page with no status is not "approved": it is included
    assert found(space, 'pages where status != "approved" order by title') == ["Concepts", "Remove | uninstall",
                                                                               "Upgrade"]  # fmt: skip
    assert found(space, "pages where review_due < today order by review_due") == ["Install"]
    assert found(space, "pages where review_due order by review_due desc") == ["Upgrade", "Install"]
    assert found(space, 'pages where tags contains "windows"') == ["Install"]
    assert found(space, "pages where weight > 1 or status in [draft]") == ["Concepts", "Upgrade"]
    assert found(space, 'pages from "how-to" order by status limit 2') == ["Install", "Upgrade"]  # no status last
    assert found(space, "tasks where not done order by due") == ["test it", "check the proxy"]
    assert found(space, "tasks where due <= today+3") == ["test it"]
    with pytest.raises(query.QueryError, match="no such folder"):
        found(space, 'pages from "gone"')
    with pytest.raises(query.QueryError, match="outside the space"):
        found(space, 'pages from ".."')


def test_a_fence_becomes_a_table_of_links_or_says_what_is_wrong(space):
    page = space / "index.md"
    text = "# Index\n\n```query\npages where status order by title\nshow title, status, review_due\n```\n\nEnd.\n"
    out = query.expand(text, page, TODAY)
    assert out == (
        "# Index\n\n| Title | Status | Review due |\n|---|---|---|\n"
        "| [[how-to/install\\|Install]] | Approved | 2027-02-01 |\n"
        "| [[how-to/upgrade\\|Upgrade]] | draft | 2027-04-01 |\n\nEnd.\n"
    )
    assert "*No tasks match this query.*" in query.expand("```query\ntasks where text = nope\n```\n", page, TODAY)
    assert "| [[how-to/remove\\|Remove \\| uninstall]] |" in query.expand("```query\npages where not status\n```\n",
                                                                       page, TODAY)  # fmt: skip
    assert query.expand("```query\npages where\n```\n", page, TODAY).startswith("> **Query:** ")
    inside = "````markdown\n```query\npages\n```\n````\n"
    assert query.expand(inside, page, TODAY) == inside  # an example in a longer fence is left as it is


def test_lint_reads_queries_and_every_output_shows_the_table(space):
    page = space / "index.md"
    page.write_text("# Index\n\n```query\npages where = 2\n```\n", encoding="utf-8")
    config = load_config(space / "techwright.yml")
    issues = DocLinter(config=config.lint).lint_text(page.read_text(encoding="utf-8"), page)
    assert [(i.rule, i.line) for i in issues if i.category == "Directive"] == [("DOC004", 3)]
    assert "the query cannot be read" in next(i.message for i in issues if i.category == "Directive")

    page.write_text("# Index\n\n```query\npages where type = explanation\n```\n", encoding="utf-8")
    joined = join_sources([Source(page)], {}, {}, "index").markdown
    assert "Concepts" in joined and "```query" not in joined


def test_a_query_keeps_to_its_space_in_a_project_inside_another(tmp_path):
    from techwright.wiki import Resolver

    (tmp_path / "techwright.yml").write_text("project:\n  name: Outer\n", encoding="utf-8")
    inner = tmp_path / "product"
    (inner / "docs" / "reqs").mkdir(parents=True)
    (inner / "techwright.yml").write_text("spaces:\n  reqs:\n    path: docs/reqs\n", encoding="utf-8")
    (inner / "docs" / "reqs" / "a.md").write_text("---\nid: FR-001\n---\n# A\n", encoding="utf-8")
    (inner / "docs" / "notes.md").write_text("---\nid: X-1\n---\n# Notes\n", encoding="utf-8")
    page = inner / "docs" / "reqs" / "index.md"
    page.write_text("# Index\n", encoding="utf-8")
    # the inner project's spaces are spaces of the outer one, for links and queries alike
    assert Resolver.for_file(page).scope(page) == (inner / "docs" / "reqs").resolve()
    assert [r["path"] for r in query.run(query.parse("pages where id"), page, TODAY)] == ["a"]
    # and a query of the project leaves out the pages of the spaces inside it
    top = inner / "index.md"
    top.write_text("# Top\n", encoding="utf-8")
    assert [r["path"] for r in query.run(query.parse("pages where id"), top, TODAY)] == ["docs/notes"]


def test_a_link_to_a_page_a_generator_writes_is_not_broken_before_it_runs(tmp_path):
    (tmp_path / "techwright.yml").write_text(
        "content:\n  generators:\n    - {type: glossary, output: terms.md}\n"
        "lint:\n  structure:\n    - {id: cap, type: requires-caption, block: fence, required_pattern: 'CAPTION'}\n",
        encoding="utf-8",
    )
    page = tmp_path / "index.md"
    page.write_text("# Index\n\nSee [[terms]] and [[gone]].\n\n```query\npages\n```\n", encoding="utf-8")
    config = load_config(tmp_path / "techwright.yml")
    found = DocLinter(config=config.lint).lint_text(page.read_text(encoding="utf-8"), page)
    assert [(i.rule, i.message) for i in found if i.category in ("Link", "Structure")] == [
        ("DOC006", "[[gone]]: no page is called 'gone'")  # the query is a table, not a figure to caption
    ]
