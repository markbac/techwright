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
import { c, cpp, csharp, java, kotlin, scala, objectiveC, dart, shader } from "@codemirror/legacy-modes/mode/clike";
import { perl } from "@codemirror/legacy-modes/mode/perl";
import { r } from "@codemirror/legacy-modes/mode/r";
import { swift } from "@codemirror/legacy-modes/mode/swift";
import { vb } from "@codemirror/legacy-modes/mode/vb";
import { verilog } from "@codemirror/legacy-modes/mode/verilog";
import { vhdl } from "@codemirror/legacy-modes/mode/vhdl";
import { protobuf } from "@codemirror/legacy-modes/mode/protobuf";
import { cmake } from "@codemirror/legacy-modes/mode/cmake";
import { haskell } from "@codemirror/legacy-modes/mode/haskell";
import { erlang } from "@codemirror/legacy-modes/mode/erlang";
import { pascal } from "@codemirror/legacy-modes/mode/pascal";
import { octave } from "@codemirror/legacy-modes/mode/octave";
import { tcl } from "@codemirror/legacy-modes/mode/tcl";
import { nginx } from "@codemirror/legacy-modes/mode/nginx";
import { groovy } from "@codemirror/legacy-modes/mode/groovy";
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
import { diagramLanguage, FENCES, ruleParser } from "./fences.js";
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
  // Source files, by their usual suffixes
  cc: () => stream(cpp), cxx: () => stream(cpp), hpp: () => stream(cpp), hh: () => stream(cpp), hxx: () => stream(cpp),
  ino: () => stream(cpp), ipp: () => stream(cpp), tpp: () => stream(cpp),
  m: () => stream(objectiveC), mm: () => stream(objectiveC), objc: () => stream(objectiveC),
  kotlin: () => stream(kotlin), kt: () => stream(kotlin), kts: () => stream(kotlin), scala: () => stream(scala),
  dart: () => stream(dart), glsl: () => stream(shader), hlsl: () => stream(shader), frag: () => stream(shader), vert: () => stream(shader),
  mjs: () => javascript().language, cjs: () => javascript().language, jsx: () => javascript({ jsx: true }).language,
  tsx: () => javascript({ typescript: true, jsx: true }).language, pyw: () => python().language, pyi: () => python().language,
  perl: () => stream(perl), pl: () => stream(perl), pm: () => stream(perl), r: () => stream(r),
  swift: () => stream(swift), vb: () => stream(vb), bas: () => stream(vb), vbs: () => stream(vb),
  verilog: () => stream(verilog), v: () => stream(verilog), sv: () => stream(verilog), svh: () => stream(verilog),
  vhdl: () => stream(vhdl), vhd: () => stream(vhdl), proto: () => stream(protobuf), protobuf: () => stream(protobuf),
  cmake: () => stream(cmake), haskell: () => stream(haskell), hs: () => stream(haskell),
  erlang: () => stream(erlang), erl: () => stream(erlang), pascal: () => stream(pascal), pas: () => stream(pascal),
  matlab: () => stream(octave), octave: () => stream(octave), tcl: () => stream(tcl), nginx: () => stream(nginx),
  groovy: () => stream(groovy), gradle: () => stream(groovy), bash_profile: () => stream(shell), zsh: () => stream(shell),
  bashrc: () => stream(shell), psm1: () => stream(powerShell), psd1: () => stream(powerShell),
  conf: () => stream(properties), env: () => stream(properties), editorconfig: () => stream(properties),
  jsonc: () => json().language, json5: () => json().language, geojson: () => json().language,
  xsd: () => xml().language, xsl: () => xml().language, xslt: () => xml().language, csproj: () => xml().language,
  vcxproj: () => xml().language, props: () => xml().language, targets: () => xml().language, resx: () => xml().language,
  plist: () => xml().language, xaml: () => xml().language, scss: () => css().language, less: () => css().language,
};

// Files known by their whole name, without a suffix of their own
const BY_NAME = { makefile: () => stream(shell), dockerfile: () => stream(dockerFile), "cmakelists.txt": () => stream(cmake),
  jenkinsfile: () => stream(groovy), vagrantfile: () => stream(ruby), gemfile: () => stream(ruby), rakefile: () => stream(ruby) };

/** The language of a fence's info string (```mermaid, ```python title="x"), or null for plain text. */
export function fenceLanguage(info) {
  const name = (info || "").trim().replace(/^\{?\.?/, "").split(/[\s{}]/)[0].toLowerCase();
  if (!name) return null;
  const mode = FENCES[name];
  if (mode) return diagramLanguage(mode) || (NAMED[mode] ? NAMED[mode]() : null);
  if (diagramLanguage("techwright-" + name)) return diagramLanguage("techwright-" + name);
  return NAMED[name] ? NAMED[name]() : null;
}

// Drawings with no grammar in the VS Code extension, for their own files
const rule = (match, style) => ({ match, flags: "", style });
const TEXT = [rule('"(?:[^"\\\\]|\\\\.)*"', "string"), rule("(?<![\\w.])-?\\d+(\\.\\d+)?(px|cm|mm|in|pt|pc|%)?", "number")];
const DRAWINGS = {
  pikchr: [
    rule("(#|//).*$", "comment"), ...TEXT, rule("<->|<-|->", "operator"), rule("^\\s*[A-Z]\\w*(?=\\s*:)", "def"),
    rule("\\b(arc|arrow|box|circle|cylinder|diamond|dot|ellipse|file|line|move|oval|spline|text)\\b", "keyword"),
    rule("\\b(above|at|below|bold|center|chop|close|color|dashed|dotted|down|even|fill|fit|from|heading|height|ht|invis|italic|left|ljust|rad|radius|right|rjust|same|then|thick|thickness|thin|to|until|up|wid|width|with)\\b", "attribute"),
    rule("\\.(n|s|e|w|ne|nw|se|sw|c|start|end)\\b", "atom"),
  ],
  railroad: [
    rule("^\\s*#.*$", "comment"), ...TEXT, rule("\\b(Terminal|NonTerminal|Comment|Skip)\\b", "def"),
    rule("\\b(Diagram|Sequence|Stack|Choice|HorizontalChoice|MultipleChoice|Optional|OptionalSequence|AlternatingSequence|OneOrMore|ZeroOrMore|Group)\\b", "keyword"),
  ],
  ditaa: [
    rule("\\bc([0-9A-F]{3}|RED|BLU|GRE|PNK|BLK|YEL)\\b", "atom"), rule("\\{(s|d|io|c|o|mo|tr)\\}", "keyword"),
    rule("[-+|=:/\\\\<>^]+|(?<=\\s)v(?=\\s|$)", "operator"),
  ],
};
const drawings = new Map();
function drawingLanguage(name) {
  if (!DRAWINGS[name]) return null;
  if (!drawings.has(name)) drawings.set(name, StreamLanguage.define(ruleParser("techwright-" + name, DRAWINGS[name])));
  return drawings.get(name);
}

// Files written in the languages techwright draws, by suffix
const DIAGRAM_FILES = { puml: "techwright-plantuml", iuml: "techwright-plantuml", plantuml: "techwright-plantuml",
  dot: "techwright-dot", gv: "techwright-dot", mmd: "techwright-mermaid", mermaid: "techwright-mermaid", bpmnt: "techwright-bpmnt", archt: "techwright-archt" };

/** The language support for a file, by its name: Markdown with techwright's fences, or the file's own. */
export function languageFor(path) {
  const suffix = (/\.([^./]+)$/.exec(path) || [])[1]?.toLowerCase() || "";
  if (suffix === "md" || suffix === "markdown") {
    // YAML front matter at the top, read as YAML
    return yamlFrontmatter({ content: markdown({ base: markdownLanguage, codeLanguages: fenceLanguage, addKeymap: true }) });
  }
  if (suffix === "html" || suffix === "htm") return html();
  if (suffix === "dsl") return structurizr();  // a Structurizr workspace: with folding of its blocks and snippets
  const name = path.slice(path.lastIndexOf("/") + 1).toLowerCase();
  const language = BY_NAME[name] ? BY_NAME[name]() : DIAGRAM_FILES[suffix] ? diagramLanguage(DIAGRAM_FILES[suffix])
    : drawingLanguage(suffix) || (suffix === "edn" ? stream(clojure) : NAMED[suffix] ? NAMED[suffix]() : null);
  return language ? new LanguageSupport(language) : [];
}
