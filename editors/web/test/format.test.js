import { test } from "node:test";
import assert from "node:assert/strict";
import { format } from "../src/format.js";

// Applies a change as the editor does, giving the text and the chosen part after it
function apply(text, from, to, kind) {
  const c = format(text, from, to, kind);
  const out = text.slice(0, c.from) + c.insert + text.slice(c.to);
  return { text: out, chosen: out.slice(c.anchor, c.head) };
}

test("bold wraps the chosen words, and unwraps them again", () => {
  const once = apply("Make this strong.", 5, 9, "bold");
  assert.deepEqual(once, { text: "Make **this** strong.", chosen: "this" });
  const at = once.text.indexOf("this");
  assert.deepEqual(apply(once.text, at, at + 4, "bold"), { text: "Make this strong.", chosen: "this" });
  assert.deepEqual(apply("Make **this** strong.", 5, 13, "bold").text, "Make this strong.");
});

test("with nothing chosen, a placeholder is put in and chosen, to type over", () => {
  assert.deepEqual(apply("A ", 2, 2, "italic"), { text: "A _italic text_", chosen: "italic text" });
  assert.deepEqual(apply("", 0, 0, "code"), { text: "`code`", chosen: "code" });
});

test("a link chooses its address to type; an address chosen becomes the target", () => {
  assert.deepEqual(apply("See the guide.", 8, 13, "link"), { text: "See the [guide](page.md).", chosen: "page.md" });
  assert.deepEqual(apply("https://example.com", 0, 19, "link"), { text: "[text](https://example.com)", chosen: "text" });
  assert.deepEqual(apply("", 0, 0, "image"), { text: "![A description of the picture](picture.png)", chosen: "A description of the picture" });
});

test("heading steps through the levels, then back to text", () => {
  let text = "Title\nbody";
  for (const want of ["## Title", "### Title", "#### Title", "Title"]) {
    text = apply(text, 2, 2, "heading").text;
    assert.equal(text.split("\n")[0], want);
  }
  assert.equal(apply("# Top", 0, 0, "heading").text, "## Top");
});

test("lists go on every chosen line, numbered in order, and come off when all have them", () => {
  const text = "one\ntwo\n\nthree";
  assert.equal(apply(text, 0, text.length, "bullet").text, "- one\n- two\n\n- three");
  assert.equal(apply(text, 0, text.length, "numbered").text, "1. one\n2. two\n\n3. three");
  assert.equal(apply("- one\n- two", 0, 11, "bullet").text, "one\ntwo");
  assert.equal(apply("- one\n- two", 0, 11, "task").text, "- [ ] one\n- [ ] two");  // one kind replaces another
  assert.equal(apply("  - nested", 4, 4, "quote").text, "  > nested");
});

test("blocks stand on lines of their own", () => {
  assert.deepEqual(apply("Before.", 7, 7, "codeblock"), { text: "Before.\n\n```\ncode\n```", chosen: "code" });
  assert.equal(apply("a\n\nb", 2, 2, "rule").text, "a\n\n---\n\nb");
  const table = apply("", 0, 0, "table");
  assert.match(table.text, /^\| Column \| Column \|\n\| -+ \| -+ \|\n/);
  assert.equal(table.chosen, "Column");
});
