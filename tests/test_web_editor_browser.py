"""The web editor in a browser: the bundled CodeMirror 6 with techwright's Markdown, served with nothing from the internet.

It runs techwright web on a free port and drives it with Playwright, in its own Chromium or the system's
Chrome. Without one the tests are skipped, unless ``TECHWRIGHT_BROWSER_TESTS=1`` (as in CI) makes that a failure.
"""

from __future__ import annotations

import os
import socket
import threading
import time

import pytest

pytest.importorskip("fastapi")
uvicorn = pytest.importorskip("uvicorn")

if os.environ.get("TECHWRIGHT_BROWSER_TESTS") == "1":
    import playwright.sync_api as playwright  # in CI a missing Playwright is a failure, not a skip
else:
    playwright = pytest.importorskip("playwright.sync_api", reason="playwright is not installed")

from techwright.hub.cli import run_hub  # noqa: E402
from techwright.web.app import Settings, create_app  # noqa: E402

GUIDE = """---
title: Guide
---

# Pump controller

[[LANDSCAPE]]

[[LANDSCAPEE]]

```mermaid
flowchart LR
  A --> B
```
"""


@pytest.fixture(scope="module")
def browser():
    attempts = []
    if os.environ.get("TECHWRIGHT_CHROMIUM"):
        attempts.append({"executable_path": os.environ["TECHWRIGHT_CHROMIUM"]})
    attempts += [{}, {"channel": "chrome"}]
    with playwright.sync_playwright() as pw:
        errors = []
        for options in attempts:
            try:
                found = pw.chromium.launch(**options)
                break
            except playwright.Error as exc:
                errors.append(str(exc).splitlines()[0])
        else:
            if os.environ.get("TECHWRIGHT_BROWSER_TESTS") == "1":
                pytest.fail(f"no browser for the editor tests: {'; '.join(errors)}")
            pytest.skip("no Chromium or Chrome for the editor tests")
        yield found
        found.close()


@pytest.fixture
def served(tmp_path):
    root = tmp_path / "ws"
    (root / "demo").mkdir(parents=True)
    (root / "demo" / "guide.md").write_text(GUIDE, encoding="utf-8")
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(create_app(Settings(root=root, git_loop=False)), port=port, log_level="warning")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 20
    while not server.started and time.time() < deadline:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}", root
    server.should_exit = True
    thread.join(10)


def test_the_editor_marks_techwright_markdown_and_saves(browser, served):
    url, root = served
    page = browser.new_page()
    errors, outside = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda request: None if request.url.startswith(url) else outside.append(request.url))
    page.goto(url + "/")
    page.click("#tree >> text=demo")
    page.click("#tree >> text=guide.md")
    page.wait_for_selector(".cm-techwright-directive")
    assert page.locator(".cm-techwright-unknown").inner_text() == "LANDSCAPEE"  # a typo stands out
    assert page.locator(".cm-techwright-code").count() == 4  # the fence's lines
    assert page.locator(".tok-heading").count() >= 1
    page.hover(".cm-techwright-directive")
    assert page.wait_for_selector(".cm-techwright-tip").inner_text() == "Landscape pages from here"

    page.click(".cm-content")
    page.keyboard.press("Control+End")
    page.keyboard.type("\nnote")
    page.wait_for_selector(".cm-tooltip-autocomplete")
    page.wait_for_timeout(200)  # CodeMirror ignores Enter for the first 75 ms after the list opens
    page.keyboard.press("Enter")  # the snippet of a note callout
    page.keyboard.type("Saved from the browser")
    page.keyboard.press("Control+s")
    deadline = time.time() + 10
    while "Saved from the browser" not in (root / "demo" / "guide.md").read_text(encoding="utf-8"):
        assert time.time() < deadline, "the file was not saved"
        time.sleep(0.1)
    assert "> [!NOTE]\n> Saved from the browser" in (root / "demo" / "guide.md").read_text(encoding="utf-8")
    assert errors == [] and outside == []
    page.close()


def test_save_with_message_history_and_a_pasted_image(browser, served):
    url, root = served
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(url + "/")
    page.click("#tree >> text=demo")
    page.click("#tree >> text=guide.md")
    page.wait_for_selector(".cm-techwright-directive")
    page.click(".cm-content")
    page.keyboard.press("Control+End")
    page.keyboard.type("\n## Limits\n")
    deadline = time.time() + 10  # a live document: the server writes it a moment after the last key
    while "## Limits" not in (root / "demo" / "guide.md").read_text(encoding="utf-8"):
        assert time.time() < deadline, "the edit did not reach the file"
        time.sleep(0.1)
    page.click("#tree >> text=demo", button="right")
    page.click("text=Save with message…")
    page.fill("#modal-body input", "First draft")
    page.click("#modal-ok")
    page.wait_for_selector("text=Saved: First draft")
    page.click("#more-button")  # History is in the editor's ⋯ menu
    page.click("#history-file")
    assert page.wait_for_selector("#history .version b").inner_text() == "First draft"

    page.click(".cm-content")
    page.keyboard.press("Control+End")
    page.evaluate("""() => { const t = new DataTransfer();
      t.items.add(new File([new Uint8Array([137, 80, 78, 71, 13, 10, 26, 10])], 'pump diagram.png', {type: 'image/png'}));
      document.querySelector('.cm-content').dispatchEvent(new ClipboardEvent('paste', {clipboardData: t, bubbles: true, cancelable: true})); }""")
    page.wait_for_function("() => document.querySelector('.cm-content').innerText.includes('assets/pump-diagram.png')")
    assert (root / "demo" / "assets" / "pump-diagram.png").read_bytes()[:4] == b"\x89PNG"
    assert errors == []
    page.close()


def test_two_people_edit_one_file_live(browser, served):
    url, root = served
    one, two = browser.new_page(), browser.new_page()
    errors = []
    for page in (one, two):
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url + "/")
        page.click("#tree >> text=demo")
        page.click("#tree >> text=guide.md")
        page.wait_for_selector(".cm-techwright-directive")
    one.wait_for_selector("#save-state:text('Live, with')")
    one.click(".cm-content")
    one.keyboard.press("Control+End")
    one.keyboard.type("\nTyped in the first window.")
    two.wait_for_function(
        "() => document.querySelector('.cm-content').innerText.includes('Typed in the first window.')"
    )
    two.wait_for_selector(".cm-ySelectionCaret")  # the first window's cursor, with its name
    deadline = time.time() + 10
    while "Typed in the first window." not in (root / "demo" / "guide.md").read_text(encoding="utf-8"):
        assert time.time() < deadline, "the edit did not reach the file"
        time.sleep(0.1)
    assert errors == []
    one.close()
    two.close()


def test_a_wiki_link_opens_its_page_and_the_picker_finds_pages(browser, served):
    url, root = served
    (root / "demo" / "install.md").write_text(
        "---\ntitle: Install guide\n---\n# Install\n\n## Windows\n", encoding="utf-8"
    )
    (root / "demo" / "home.md").write_text("# Home\n\nRead [[Install guide#Windows]] first.\n", encoding="utf-8")
    assert run_hub(["index", "--root", str(root)]) == 0  # as the server does every 30 s for files changed elsewhere
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(url + "/")
    page.click("#tree >> text=demo")
    page.click("#tree >> text=home.md")
    page.click(".cm-techwright-wikilink", modifiers=["Control"])
    page.wait_for_selector("#file-path:text('demo/install.md')", state="attached")  # the header shows it
    page.keyboard.press("Control+k")
    page.keyboard.type("home")  # straight away: the picker has the focus as soon as it opens
    page.wait_for_selector(".picker-item.chosen:has-text('demo/home.md')")
    page.keyboard.press("Enter")
    page.wait_for_selector("#file-path:text('demo/home.md')", state="attached")  # the header shows it
    assert errors == []
    page.close()


def test_a_new_page_of_a_type_from_the_spaces_blueprint(browser, served):
    url, root = served
    (root / "demo" / "techwright.yml").write_text("blueprint: diataxis\n", encoding="utf-8")
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(url + "/")
    page.click("#tree >> text=demo", button="right")
    page.click("text=New page of type… (Diátaxis)")
    page.select_option("#modal-body select", "how-to")
    page.fill("#modal-body input", "Change the filter")
    page.click("#modal-ok")
    page.wait_for_selector(
        "#file-path:text('demo/how-to/change-the-filter.md')", state="attached"
    )  # the header shows it
    page.wait_for_function("() => document.querySelector('.cm-content').innerText.includes('## Before you start')")
    assert errors == []
    page.close()


def test_a_diagram_is_made_edited_seen_and_downloaded_on_the_diagrams_page(browser, served):
    url, root = served
    page = browser.new_page()
    errors, outside = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda r: None if r.url.startswith((url, "blob:", "data:")) else outside.append(r.url))

    def draw(route):  # the tools are not here: a picture, or the error Mermaid gives
        text = route.request.post_data_json.get("text") or ""
        issue = {
            "line": 2,
            "column": None,
            "severity": "error",
            "rule": "mermaid",
            "message": "Bad",
            "suggestion": None,
        }
        wrong = "WRONG" in text
        svg = (
            None
            if wrong
            else '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 200"><rect width="9" height="9"/></svg>'
        )
        route.fulfill(json={"svg": svg, "png": None, "views": [], "error": "Bad" if wrong else None,
                            "issues": [issue] if wrong else []})  # fmt: skip

    page.route("**/api/diagrams/draw", draw)
    page.route("**/api/diagrams/example/*", lambda route: route.fulfill(status=404))
    page.route("**/api/diagrams/export", lambda route: route.fulfill(
        body=b"png", headers={"content-disposition": "attachment; filename*=UTF-8''order%20flow.png"}))  # fmt: skip
    page.goto(url + "/diagrams")
    page.click(".card >> text=Mermaid")
    page.fill("#new-name", "order flow")
    page.click("#new-form >> text=Create")
    page.wait_for_selector("#drawing:not([hidden])")
    assert (root / "demo" / "order flow.mmd").is_file()
    assert page.locator(".cm-content .tok-keyword").count() >= 1  # highlighted
    assert "Flowchart" in page.inner_text("#help")
    assert page.evaluate("document.getElementById('drawing').naturalWidth") == 400  # its own size, not 300 x 150

    page.click("#actual")
    assert page.inner_text("#level") == "100%"
    with page.expect_download() as download:
        page.click("text=Download PNG")
    assert download.value.suggested_filename == "order flow.png"

    page.click(".cm-content")
    page.keyboard.press("Control+End")
    page.keyboard.type("WRONG")
    page.wait_for_selector("#problems >> text=Line 2: Bad")
    assert page.locator(".d-stage.stale").count() == 1  # the last good drawing stays

    page.goto(url + "/diagrams?path=demo%2Forder+flow.mmd&view=1")
    page.wait_for_selector("#drawing:not([hidden])")
    assert not page.is_visible("#edit")
    assert errors == [] and outside == []
    page.close()
