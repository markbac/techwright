// The Structurizr DSL in the web editor (src/structurizr.js): its tokens, its blocks for folding, and its snippets.

import { test } from "node:test";
import assert from "node:assert";
import { StringStream } from "@codemirror/language";
import { SNIPPETS, blockEnd, parser } from "../src/structurizr.js";

// Each token of the lines as "style:text", with the state carried from line to line
function tokens(...lines) {
  const state = parser.startState();
  const found = [];
  for (const line of lines) {
    const stream = new StringStream(line, 4, 2);
    while (!stream.eol()) {
      const style = parser.token(stream, state);
      const text = stream.current();
      if (style) found.push(`${style}:${text}`);
      stream.start = stream.pos;
    }
  }
  return found;
}

test("elements, identifiers, names and the relationship arrow", () => {
  assert.deepStrictEqual(tokens('user = person "User" "Uses it"'),
    ["variableName:user", "operator:=", "def:person", 'string:"User"', 'string:"Uses it"']);
  assert.deepStrictEqual(tokens('user -> app "Uses" "HTTPS"'),
    ["variableName:user", "operator:->", "variableName:app", 'string:"Uses"', 'string:"HTTPS"']);
  assert.deepStrictEqual(tokens("app = softwareSystem \"App\" {"),
    ["variableName:app", "operator:=", "def:softwareSystem", 'string:"App"', "bracket:{"]);
});

test("directives, views, statements, styles and colours", () => {
  assert.deepStrictEqual(tokens("!include model.dsl"), ["meta:!include", "variableName:model.dsl"]);
  assert.deepStrictEqual(tokens("!identifiers hierarchical"), ["meta:!identifiers", "variableName:hierarchical"]);
  assert.deepStrictEqual(tokens('systemContext app "Context" {'), ["keyword:systemContext", "variableName:app", 'string:"Context"', "bracket:{"]);
  assert.deepStrictEqual(tokens("include *"), ["atom:include"]);
  assert.deepStrictEqual(tokens("autoLayout lr"), ["atom:autoLayout", "atom:lr"]);
  assert.deepStrictEqual(tokens("background #1168bd"), ["atom:background", "number:#1168bd"]);
});

test("comments of every kind, and strings that hold comment marks", () => {
  assert.deepStrictEqual(tokens("// a note"), ["comment:// a note"]);
  assert.deepStrictEqual(tokens("  # a note"), ["comment:# a note"]);
  assert.deepStrictEqual(tokens("/* one", "two */ person"), ["comment:/* one", "comment:two */", "def:person"]);
  assert.deepStrictEqual(tokens('a = person "A // not a comment"'), ["variableName:a", "operator:=", "def:person", 'string:"A // not a comment"']);
});

test("a block folds to its closing brace, skipping braces in strings and comments", () => {
  const lines = [
    "workspace {",           // 0
    "  model {",             // 1
    '    a = person "{x}"',  // 2
    "    // }",              // 3
    "    b = softwareSystem \"B\" {", // 4
    "    }",                 // 5
    "  }",                   // 6
    "}",                     // 7
  ];
  assert.strictEqual(blockEnd(lines, 0), 7);
  assert.strictEqual(blockEnd(lines.slice(1), 0), 5);  // model closes on line 6, which is 5 from it
  assert.strictEqual(blockEnd(["x { y }"], 0), null);   // opened and closed on one line: nothing to fold
  assert.strictEqual(blockEnd(["no block"], 0), null);
});

test("snippets for the common elements, relationships and views", () => {
  const labels = SNIPPETS.map((s) => s.label);
  for (const wanted of ["person", "softwareSystem", "container", "component", "relationship", "systemContext view",
    "container view", "component view", "dynamic view", "deployment view", "element style", "workspace"]) {
    assert.ok(labels.includes(wanted), wanted);
  }
});
