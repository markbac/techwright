// The Structurizr DSL in the web editor: highlighting, folding of { … } blocks, and snippets for the common
// elements, relationships and views. A stream tokenizer, as for the other diagram languages: the DSL is
// line-based, and structurizr-cli is the judge of what is valid (its findings are shown by Lint).

import { LanguageSupport, StreamLanguage, foldService } from "@codemirror/language";
import { snippetCompletion } from "@codemirror/autocomplete";

// What a word is, in the order it is checked
const ELEMENTS = new Set(["person", "softwareSystem", "container", "component", "deploymentEnvironment", "deploymentNode",
  "infrastructureNode", "softwareSystemInstance", "containerInstance", "element", "group", "enterprise"]);
const VIEWS = new Set(["systemLandscape", "systemContext", "filtered", "dynamic", "deployment", "custom", "image"]);
const BLOCKS = new Set(["workspace", "model", "views", "styles", "configuration", "properties", "perspectives", "branding",
  "terminology", "users", "documentation", "decisions", "relationship", "archetypes", "extends"]);
const STATEMENTS = new Set(["include", "exclude", "autoLayout", "autolayout", "animation", "title", "description", "default",
  "theme", "themes", "scope", "visibility", "name", "tags", "tag", "url", "technology", "instances", "healthCheck",
  "this", "plantuml", "mermaid", "kroki", "image"]);
const STYLES = new Set(["shape", "background", "color", "colour", "stroke", "strokeWidth", "fontSize", "border", "opacity",
  "metadata", "icon", "width", "height", "routing", "thickness", "dashed", "style", "position", "iconPosition", "font", "logo",
  "properties"]);

export const parser = {
  name: "structurizr",
  startState: () => ({ comment: false }),
  token(stream, state) {
    if (state.comment) {
      if (stream.skipTo("*/")) { stream.match("*/"); state.comment = false; } else stream.skipToEnd();
      return "comment";
    }
    if (stream.eatSpace()) return null;
    if (stream.match("/*")) {
      if (stream.skipTo("*/")) stream.match("*/"); else { stream.skipToEnd(); state.comment = true; }
      return "comment";
    }
    if (stream.match("//")) { stream.skipToEnd(); return "comment"; }
    if (stream.peek() === "#" && stream.column() === stream.indentation()) { stream.skipToEnd(); return "comment"; }
    if (stream.match(/^"(?:[^"\\]|\\.)*"?/)) return "string";
    if (stream.match(/^#[0-9a-fA-F]{3,8}\b/)) return "number";
    if (stream.match(/^!\w+/)) return "meta";  // !include, !identifiers, !docs, !adrs, !const, !element …
    if (stream.match("->")) return "operator";
    if (stream.match(/^[{}]/)) return "bracket";
    if (stream.match("=")) return "operator";
    if (stream.match(/^-?\d+(\.\d+)?\b/)) return "number";
    const word = stream.match(/^[\w.-]+/);
    if (word) {
      const text = word[0];
      if (ELEMENTS.has(text)) return "def";
      if (VIEWS.has(text) || BLOCKS.has(text)) return "keyword";
      if (STATEMENTS.has(text) || STYLES.has(text)) return "atom";
      if (/^(true|false|tb|bt|lr|rl)$/i.test(text)) return "atom";
      if (stream.match(/^\s*=/, false)) return "variableName";  // an identifier being defined
      return "variableName";
    }
    stream.next();
    return null;
  },
  languageData: { commentTokens: { line: "//", block: { open: "/*", close: "*/" } }, indentOnInput: /^\s*\}$/ },
};

/** The last line (from 0) of the block a line opens with {, or null: braces in strings and comments are not counted. */
export function blockEnd(lines, start) {
  let depth = 0, comment = false, opened = false;
  for (let index = start; index < lines.length; index++) {
    const line = lines[index];
    for (let at = 0; at < line.length; at++) {
      const pair = line.slice(at, at + 2);
      if (comment) { if (pair === "*/") { comment = false; at++; } continue; }
      if (pair === "/*") { comment = true; at++; continue; }
      if (pair === "//") break;
      const char = line[at];
      if (char === "#" && !line.slice(0, at).trim()) break;
      if (char === '"') { at++; while (at < line.length && line[at] !== '"') at += line[at] === "\\" ? 2 : 1; continue; }
      if (char === "{") { depth++; opened = true; } else if (char === "}") depth--;
      if (opened && depth === 0) return index > start ? index : null;
    }
    if (index === start && (!opened || depth <= 0)) return null;
  }
  return null;
}

// Folding: a line that opens a block folds to the line before the one that closes it
const folds = foldService.of((state, lineStart) => {
  const line = state.doc.lineAt(lineStart);
  if (!line.text.includes("{")) return null;
  const lines = [];
  for (let n = line.number; n <= state.doc.lines && lines.length < 5000; n++) lines.push(state.doc.line(n).text);
  const end = blockEnd(lines, 0);
  if (end === null) return null;
  const close = state.doc.line(line.number + end);
  const brace = close.text.lastIndexOf("}");
  return { from: line.to, to: close.from + Math.max(0, brace) };
});

// Snippets: ${name} is a field Tab moves through
export const SNIPPETS = [
  ["person", '${id} = person "${Name}" "${What they do}"', "A person who uses the system"],
  ["softwareSystem", '${id} = softwareSystem "${Name}" "${What it does}" {\n\t${}\n}', "A software system"],
  ["container", '${id} = container "${Name}" "${What it does}" "${Technology}"', "A container: an application or data store"],
  ["component", '${id} = component "${Name}" "${What it does}" "${Technology}"', "A component inside a container"],
  ["relationship", '${source} -> ${destination} "${Uses}" "${Technology}"', "A relationship"],
  ["systemContext view", 'systemContext ${system} "${Key}" {\n\tinclude *\n\tautoLayout\n}', "The people and systems around one system"],
  ["container view", 'container ${system} "${Key}" {\n\tinclude *\n\tautoLayout\n}', "The containers of a system"],
  ["component view", 'component ${container} "${Key}" {\n\tinclude *\n\tautoLayout\n}', "The components of a container"],
  ["dynamic view", 'dynamic ${scope} "${Key}" "${What happens}" {\n\t${a} -> ${b} "${Step}"\n\tautoLayout\n}', "Steps in order"],
  ["deployment view", 'deployment ${system} "${Environment}" "${Key}" {\n\tinclude *\n\tautoLayout\n}', "Where the containers run"],
  ["deploymentEnvironment", 'deploymentEnvironment "${Live}" {\n\tdeploymentNode "${Server}" "" "${Technology}" {\n\t\tcontainerInstance ${container}\n\t}\n}', "A deployment environment with a node"],
  ["element style", 'element "${Tag}" {\n\tbackground ${#1168bd}\n\tcolor ${#ffffff}\n\tshape ${RoundedBox}\n}', "How elements with a tag are drawn"],
  ["workspace", 'workspace "${Name}" "${Description}" {\n\t!identifiers hierarchical\n\n\tmodel {\n\t\t${}\n\t}\n\n\tviews {\n\t\tstyles {\n\t\t}\n\t}\n}', "A whole workspace"],
].map(([label, template, detail]) => snippetCompletion(template, { label, detail, type: "keyword" }));

function snippetSource(context) {
  const word = context.matchBefore(/[\w>-]*/);
  if (!word || (word.from === word.to && !context.explicit)) return null;
  return { from: word.from, options: SNIPPETS, validFor: /^[\w>-]*$/ };
}

export const structurizrLanguage = StreamLanguage.define(parser);

/** The Structurizr DSL, with folding and snippets. */
export function structurizr() {
  return new LanguageSupport(structurizrLanguage, [folds, structurizrLanguage.data.of({ autocomplete: snippetSource })]);
}
