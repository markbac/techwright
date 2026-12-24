// The editor of techwright web: CodeMirror 6 with techwright's Markdown. The page (app.js) uses it through
// window.TechwrightEditor.create(), which keeps one editing state per open file and shows one at a time.

import { Annotation, EditorState, RangeSet, StateEffect, StateField } from "@codemirror/state";
import {
  Decoration, EditorView, GutterMarker, ViewPlugin, crosshairCursor, gutter, drawSelection, dropCursor, highlightActiveLine,
  highlightActiveLineGutter, highlightSpecialChars, hoverTooltip, keymap, lineNumbers, rectangularSelection,
} from "@codemirror/view";
import { defaultKeymap, history, historyKeymap, indentLess, indentMore } from "@codemirror/commands";
import { bracketMatching, foldGutter, foldKeymap, foldService, indentOnInput, indentUnit, syntaxHighlighting } from "@codemirror/language";
import { autocompletion, completionKeymap } from "@codemirror/autocomplete";
import { highlightSelectionMatches, openSearchPanel, searchKeymap } from "@codemirror/search";
import { classHighlighter, tagHighlighter, tags } from "@lezer/highlight";
import { foldingRanges } from "../../vscode/src/folding.js";
import { languageFor } from "./languages.js";
import { directiveAt, scan, tooltip, wikiLinkAt } from "./marks.js";
import { snippetSource } from "./snippets.js";
import { format } from "./format.js";
import * as Y from "yjs";
import { WebsocketProvider } from "y-websocket";
import { yCollab, yUndoManagerKeymap } from "y-codemirror.next";

// Classes for what classHighlighter leaves out, styled in app.css with the page's colours
const moreClasses = tagHighlighter([
  { tag: tags.attributeName, class: "tok-attributeName" }, { tag: tags.tagName, class: "tok-tagName" },
  { tag: tags.quote, class: "tok-quote" }, { tag: tags.heading1, class: "tok-heading1" },
  { tag: tags.heading2, class: "tok-heading2" }, { tag: tags.processingInstruction, class: "tok-markup" },
]);

// A change the page made (a file read again), not the user's typing
const reload = Annotation.define();

// --- techwright's own Markdown ------------------------------------------------------------------------

function decorations(doc) {
  const { marks, code } = scan(doc.toString());
  const ranges = code.map((at) => Decoration.line({ class: "cm-techwright-code" }).range(at));
  for (const mark of marks) {
    if (mark.to > mark.from) ranges.push(Decoration.mark({ class: "cm-techwright-" + mark.cls }).range(mark.from, mark.to));
  }
  return Decoration.set(ranges, true);
}

const techwrightMarks = ViewPlugin.fromClass(class {
  constructor(view) { this.decorations = decorations(view.state.doc); }
  update(update) { if (update.docChanged) this.decorations = decorations(update.state.doc); }
}, { decorations: (plugin) => plugin.decorations });

// Hover a directive to see what it does; one techwright does not know says so
const directiveHover = hoverTooltip((view, pos) => {
  const line = view.state.doc.lineAt(pos);
  const found = directiveAt(line.text);
  if (!found || pos < line.from + found.from || pos > line.from + found.to) return null;
  return {
    pos: line.from + found.from, end: line.from + found.to, above: true,
    create: () => { const dom = document.createElement("div"); dom.className = "cm-techwright-tip"; dom.textContent = tooltip(found.name); return { dom }; },
  };
});

// Ctrl+click (Cmd+click on a Mac) a wiki link to go to its page; pointing at one says so
function followLinks(handlers) {
  return [
    EditorView.domEventHandlers({
      mousedown(event, view) {
        if (!(event.ctrlKey || event.metaKey) || !handlers.onWikiLink) return false;
        const pos = view.posAtCoords({ x: event.clientX, y: event.clientY });
        if (pos == null) return false;
        const line = view.state.doc.lineAt(pos);
        const found = wikiLinkAt(line.text, pos - line.from);
        if (!found) return false;
        event.preventDefault();
        handlers.onWikiLink(found.link);
        return true;
      },
    }),
    hoverTooltip((view, pos) => {
      const line = view.state.doc.lineAt(pos);
      const found = wikiLinkAt(line.text, pos - line.from);
      if (!found) return null;
      return {
        pos: line.from + found.from, end: line.from + found.to, above: true,
        create: () => { const dom = document.createElement("div"); dom.className = "cm-techwright-tip"; dom.textContent = (/Mac/.test(navigator.platform) ? "Cmd" : "Ctrl") + "+click to open the page"; return { dom }; },
      };
    }),
  ];
}

// Folding of techwright's blocks, as the VS Code extension folds them: [[IF:]] to [[ENDIF]], ::: divs and the rest
const foldEnds = new WeakMap();
const techwrightFolding = foldService.of((state, lineStart) => {
  let ends = foldEnds.get(state.doc);
  if (!ends) {
    ends = new Map(foldingRanges(state.doc.toString().split("\n")).map((r) => [r.start, r.end]));
    foldEnds.set(state.doc, ends);
  }
  const line = state.doc.lineAt(lineStart);
  const end = ends.get(line.number - 1);
  return end === undefined ? null : { from: line.to, to: state.doc.line(end + 1).to };
});

// --- a line shown for a moment, such as the one a lint issue is on ----------------------------------------

const flash = StateEffect.define();
const flashed = StateField.define({
  create: () => Decoration.none,
  update(value, tr) {
    value = value.map(tr.changes);
    for (const effect of tr.effects) {
      if (effect.is(flash)) value = effect.value === null ? Decoration.none : Decoration.set([Decoration.line({ class: "cm-flash" }).range(effect.value)]);
    }
    return value;
  },
  provide: (field) => EditorView.decorations.from(field),
});

// --- the issues lint found as you typed: a dot in the gutter, the words underlined, the message on hover ----------

const setIssues = StateEffect.define();
const RANK = { error: 0, warning: 1, info: 2 };

class IssueDot extends GutterMarker {
  constructor(severity, text) { super(); this.severity = severity; this.text = text; }
  eq(other) { return other.severity === this.severity && other.text === this.text; }
  toDOM() {
    const dot = document.createElement("span");
    dot.className = "cm-issue-dot cm-issue-" + this.severity;
    dot.title = this.text;
    return dot;
  }
}

function issueSet(state, list) {
  const marks = [], dots = [], byLine = new Map();
  for (const issue of list) {
    if (!(issue.line >= 1 && issue.line <= state.doc.lines)) continue;
    (byLine.get(issue.line) || byLine.set(issue.line, []).get(issue.line)).push(issue);
  }
  for (const [number, found] of [...byLine.entries()].sort((a, b) => a[0] - b[0])) {
    const line = state.doc.line(number);
    found.sort((a, b) => RANK[a.severity] - RANK[b.severity]);
    const text = found.map((i) => `${i.message}${i.suggestion ? " → " + i.suggestion : ""} (${i.rule})`).join("\n");
    dots.push(new IssueDot(found[0].severity, text).range(line.from));
    const start = line.text.search(/\S/);
    if (start < 0) continue;
    for (const issue of found) {  // a column: the word there; else the line's words
      let from = line.from + start, to = line.to;
      if (issue.column) {
        const at = Math.min(issue.column - 1, line.length);
        const word = /^[\w'-]+/.exec(line.text.slice(at));
        from = line.from + at; to = from + (word ? word[0].length : 1);
      }
      if (to > from) marks.push(Decoration.mark({ class: "cm-issue cm-issue-" + issue.severity, attributes: { title: text } }).range(from, Math.min(to, line.to)));
    }
  }
  marks.sort((a, b) => a.from - b.from || a.value.startSide - b.value.startSide);
  return { marks: Decoration.set(marks, true), dots: RangeSet.of(dots, true) };
}

const issues = StateField.define({
  create: () => ({ marks: Decoration.none, dots: RangeSet.empty }),
  update(value, tr) {
    for (const effect of tr.effects) if (effect.is(setIssues)) return issueSet(tr.state, effect.value);
    return tr.docChanged ? { marks: value.marks.map(tr.changes), dots: value.dots.map(tr.changes) } : value;
  },
  provide: (field) => [
    EditorView.decorations.from(field, (value) => value.marks),
    gutter({ class: "cm-issue-gutter", markers: (view) => view.state.field(field).dots }),
  ],
});

// Tab indents a selection, else puts two spaces
function tab(view) {
  if (view.state.selection.ranges.some((r) => !r.empty)) return indentMore(view);
  view.dispatch(view.state.replaceSelection("  "), { scrollIntoView: true, userEvent: "input" });
  return true;
}

// --- the editor ------------------------------------------------------------------------------------------

function extensions(path, handlers, live = null) {
  const markdown = /\.(md|markdown)$/i.test(path);
  return [
    lineNumbers(), highlightActiveLineGutter(), highlightSpecialChars(), live ? live : history(), foldGutter(), drawSelection(),
    dropCursor(), EditorState.allowMultipleSelections.of(true), indentOnInput(), bracketMatching(),
    rectangularSelection(), crosshairCursor(), highlightActiveLine(), highlightSelectionMatches(),
    syntaxHighlighting(classHighlighter), syntaxHighlighting(moreClasses), EditorView.lineWrapping, indentUnit.of("  "), EditorState.tabSize.of(4),
    flashed, languageFor(path),
    markdown ? [issues, techwrightMarks, directiveHover, followLinks(handlers), techwrightFolding, autocompletion({ override: [snippetSource] })]
      : [handlers.issues ? issues : [], autocompletion()],
    keymap.of([
      { key: "Mod-s", preventDefault: true, run: () => { handlers.onSave(); return true; } },
      { key: "Tab", run: tab, shift: indentLess },
      ...(markdown ? [
        { key: "Mod-b", preventDefault: true, run: (view) => formatIn(view, "bold") },
        { key: "Mod-i", preventDefault: true, run: (view) => formatIn(view, "italic") },
        { key: "Mod-Shift-k", preventDefault: true, run: (view) => formatIn(view, "link") },
      ] : []),
      ...completionKeymap, ...searchKeymap, ...foldKeymap, ...(live ? yUndoManagerKeymap : historyKeymap), ...defaultKeymap,
    ]),
    // Files pasted or dropped: the page keeps them beside the file and puts in a link
    EditorView.domEventHandlers({
      paste(event, view) { return files(event.clipboardData, view.state.selection.main.head, handlers); },
      drop(event, view) {
        const at = view.posAtCoords({ x: event.clientX, y: event.clientY }) ?? view.state.selection.main.head;
        return files(event.dataTransfer, at, handlers, event);
      },
    }),
    // Any change, a live document's too, with what the page does with it, such as lint as you type
    EditorView.updateListener.of((update) => { if (update.docChanged && handlers.onEdit) handlers.onEdit(); }),
    // A live document is saved by the server: it has no unsaved state
    live ? [] : EditorView.updateListener.of((update) => {
      if (update.docChanged && !update.transactions.some((tr) => tr.annotation(reload))) handlers.onChange();
    }),
  ];
}

/** One of the writing toolbar's changes (format.js) to the selection. */
function formatIn(view, kind) {
  const { from, to } = view.state.selection.main;
  const change = format(view.state.doc.toString(), from, to, kind);
  view.dispatch({ changes: { from: change.from, to: change.to, insert: change.insert },
    selection: { anchor: change.anchor, head: change.head }, scrollIntoView: true, userEvent: "input" });
  view.focus();
  return true;
}

function files(transfer, at, handlers, event) {
  const list = transfer ? [...transfer.files] : [];
  if (!list.length || !handlers.onFiles) return false;
  if (event) event.preventDefault();
  handlers.onFiles(list, at);
  return true;
}

/** An editor in ``host``. ``onChange`` is called when the user changes the shown file, ``onSave`` on Ctrl+S.
 * With ``issues``, any file can show issues (setIssues), as the diagrams page's do, not Markdown alone. */
function create(host, handlers) {
  const view = new EditorView({ parent: host });
  let current = null;

  class Doc {
    constructor(text, path, live = null) { this.state = EditorState.create({ doc: text, extensions: extensions(path, handlers, live) }); }
    getValue() { return (this === current ? view.state : this.state).doc.toString(); }
    setValue(text) {
      const spec = { changes: { from: 0, to: this.getValue().length, insert: text }, annotations: reload.of(true) };
      if (this === current) view.dispatch(spec); else this.state = this.state.update(spec).state;
    }
  }

  /**
   * A file's live document, shared with everyone who has it open: resolves once it has the server's text.
   * ``person`` is {name, id}; ``onPeople(names)`` hears who else is there. ``onLost()`` is called when the server
   * refuses this document as an earlier room's (after the server restarted, or the room ended): merged, its text
   * would be there twice, so the page opens the file again instead.
   */
  function newLiveDoc(path, person, onPeople, onLost) {
    const ydoc = new Y.Doc();
    const base = (location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/live";
    const provider = new WebsocketProvider(base, path.split("/").map(encodeURIComponent).join("/"), ydoc);
    const hue = [...String(person.id ?? person.name)].reduce((h, c) => (h * 31 + c.charCodeAt(0)) % 360, 7);
    provider.awareness.setLocalStateField("user", { name: person.name, color: `hsl(${hue} 70% 45%)`, colorLight: `hsl(${hue} 70% 45% / .2)` });
    provider.on("connection-close", (event) => {
      if (event && event.code === 4409) {  // STALE in techwright/hub/live.py
        provider.disconnect();  // no reconnecting with this document
        if (onLost) onLost();
      }
    });
    provider.awareness.on("change", () => {
      const others = [...provider.awareness.getStates().entries()].filter(([id]) => id !== ydoc.clientID).map(([, s]) => s.user && s.user.name).filter(Boolean);
      if (onPeople) onPeople(others);
    });
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => { provider.destroy(); reject(new Error("The live document did not answer")); }, 8000);
      provider.once("sync", () => {
        clearTimeout(timer);
        const ytext = ydoc.getText("text");
        const doc = new Doc(ytext.toString(), path, yCollab(ytext, provider.awareness, { undoManager: new Y.UndoManager(ytext) }));
        doc.live = true;
        doc.close = () => { provider.destroy(); ydoc.destroy(); };
        resolve(doc);
      });
    });
  }

  return {
    newDoc: (text, path) => new Doc(text, path),
    newLiveDoc,
    swapDoc(doc) {
      if (current === doc) return;
      if (current) current.state = view.state;
      current = doc;
      view.setState(doc.state);
    },
    getValue: () => view.state.doc.toString(),
    /** A writing toolbar change to the selection: bold, italic, code, strike, link, image, heading, bullet, numbered,
     * task, quote, codeblock, table or rule. */
    format: (kind) => formatIn(view, kind),
    /** Show lint's issues in the shown file: [{line, column, severity, message, suggestion, rule}]. */
    setIssues(list) { if (view.state.field(issues, false)) view.dispatch({ effects: setIssues.of(list || []) }); },
    getWrapperElement: () => view.dom,
    refresh: () => view.requestMeasure(),
    focus: () => view.focus(),
    find: () => openSearchPanel(view),
    /** Put text in at a place in the shown file (its end when the place is beyond it). */
    insert(text, at) {
      const pos = Math.min(at ?? view.state.selection.main.head, view.state.doc.length);
      view.dispatch({ changes: { from: pos, insert: text }, selection: { anchor: pos + text.length }, userEvent: "input" });
    },
    /** Go to a line (from 1) and show it for a moment. */
    jumpTo(number) {
      const line = view.state.doc.line(Math.min(Math.max(1, number), view.state.doc.lines));
      view.dispatch({ selection: { anchor: line.from }, effects: [flash.of(line.from), EditorView.scrollIntoView(line.from, { y: "center" })] });
      setTimeout(() => view.dispatch({ effects: flash.of(null) }), 2500);
      view.focus();
    },
  };
}

window.TechwrightEditor = { create };
