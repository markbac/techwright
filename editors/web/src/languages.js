// The language of each file the editor opens, and of each fenced code block in Markdown.

import { LanguageSupport, StreamLanguage } from "@codemirror/language";
import { markdown, markdownLanguage } from "@codemirror/lang-markdown";
import { yaml, yamlFrontmatter } from "@codemirror/lang-yaml";
import { json } from "@codemirror/lang-json";
import { javascript } from "@codemirror/lang-javascript";
import { python } from "@codemirror/lang-python";
import { xml } from "@codemirror/lang-xml";
import { html } from "@codemirror/lang-html";
import { css } from "@codemirror/lang-css";
import { shell } from "@codemirror/legacy-modes/mode/shell";
import { powerShell } from "@codemirror/legacy-modes/mode/powershell";
import { standardSQL } from "@codemirror/legacy-modes/mode/sql";
import { c, cpp, csharp, java } from "@codemirror/legacy-modes/mode/clike";
import { go } from "@codemirror/legacy-modes/mode/go";
import { rust } from "@codemirror/legacy-modes/mode/rust";
import { toml } from "@codemirror/legacy-modes/mode/toml";
import { properties } from "@codemirror/legacy-modes/mode/properties";
import { dockerFile } from "@codemirror/legacy-modes/mode/dockerfile";
import { lua } from "@codemirror/legacy-modes/mode/lua";
import { diff } from "@codemirror/legacy-modes/mode/diff";
import { clojure } from "@codemirror/legacy-modes/mode/clojure";
import { ruby } from "@codemirror/legacy-modes/mode/ruby";
import { stex } from "@codemirror/legacy-modes/mode/stex";
import { diagramLanguage, FENCES } from "./fences.js";
import { structurizr, structurizrLanguage } from "./structurizr.js";

const legacy = new Map();
const stream = (parser) => {
  if (!legacy.has(parser)) legacy.set(parser, StreamLanguage.define(parser));
  return legacy.get(parser);
};

// Languages by the names a fence or a file suffix gives them
const NAMED = {
  python: () => python().language, py: () => python().language,
  javascript: () => javascript().language, js: () => javascript().language,
  typescript: () => javascript({ typescript: true }).language, ts: () => javascript({ typescript: true }).language,
  json: () => json().language, "application/json": () => json().language,
  yaml: () => yaml().language, yml: () => yaml().language,
  xml: () => xml().language, svg: () => xml().language, bpmn: () => xml().language,
  html: () => html().language, css: () => css().language,
  bash: () => stream(shell), sh: () => stream(shell), shell: () => stream(shell), console: () => stream(shell),
  powershell: () => stream(powerShell), ps1: () => stream(powerShell), pwsh: () => stream(powerShell),
  sql: () => stream(standardSQL),
  c: () => stream(c), h: () => stream(c), cpp: () => stream(cpp), "c++": () => stream(cpp),
  csharp: () => stream(csharp), cs: () => stream(csharp), java: () => stream(java),
  go: () => stream(go), rust: () => stream(rust), rs: () => stream(rust),
  toml: () => stream(toml), ini: () => stream(properties), cfg: () => stream(properties), properties: () => stream(properties),
  dockerfile: () => stream(dockerFile), docker: () => stream(dockerFile),
  lua: () => stream(lua), diff: () => stream(diff), patch: () => stream(diff),
  clojure: () => stream(clojure), ruby: () => stream(ruby), rb: () => stream(ruby),
  latex: () => stream(stex), tex: () => stream(stex),
  structurizr: () => structurizrLanguage, dsl: () => structurizrLanguage,
};

/** The language of a fence's info string (```mermaid, ```python title="x"), or null for plain text. */
export function fenceLanguage(info) {
  const name = (info || "").trim().replace(/^\{?\.?/, "").split(/[\s{}]/)[0].toLowerCase();
  if (!name) return null;
  const mode = FENCES[name];
  if (mode) return diagramLanguage(mode) || (NAMED[mode] ? NAMED[mode]() : null);
  if (diagramLanguage("techwright-" + name)) return diagramLanguage("techwright-" + name);
  return NAMED[name] ? NAMED[name]() : null;
}

// Files written in the languages techwright draws, by suffix
const DIAGRAM_FILES = { puml: "techwright-plantuml", iuml: "techwright-plantuml", plantuml: "techwright-plantuml",
  dot: "techwright-dot", gv: "techwright-dot", mmd: "techwright-mermaid", bpmnt: "techwright-bpmnt", archt: "techwright-archt" };

/** The language support for a file, by its name: Markdown with techwright's fences, or the file's own. */
export function languageFor(path) {
  const suffix = (/\.([^./]+)$/.exec(path) || [])[1]?.toLowerCase() || "";
  if (suffix === "md" || suffix === "markdown") {
    // YAML front matter at the top, read as YAML
    return yamlFrontmatter({ content: markdown({ base: markdownLanguage, codeLanguages: fenceLanguage, addKeymap: true }) });
  }
  if (suffix === "html" || suffix === "htm") return html();
  if (suffix === "dsl") return structurizr();  // a Structurizr workspace: with folding of its blocks and snippets
  const language = DIAGRAM_FILES[suffix] ? diagramLanguage(DIAGRAM_FILES[suffix]) : NAMED[suffix] ? NAMED[suffix]() : null;
  return language ? new LanguageSupport(language) : [];
}
