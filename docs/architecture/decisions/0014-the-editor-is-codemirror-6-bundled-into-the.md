---
title: "AD-14 The editor is CodeMirror 6, bundled into the package"
type: decision
control: none
status: accepted
---

# AD-14 The editor is CodeMirror 6, bundled into the package

## Context

the editor was CodeMirror 5 from a CDN, so it needed the internet, and live editing with Yjs needs CodeMirror 6. Building the wiki on CodeMirror 5 would mean building it twice.

## Decision

`editors/web` holds the editor's sources and an esbuild script that bundles CodeMirror 6 and them into `src/techwright/web/static/editor.js`. The highlighting rules of the diagram fences are generated from the VS Code extension's grammars, and the folding and snippets are the extension's own code and files. CI checks that the bundle is what the sources build.

## Consequences

`pip install` needs no Node, and the page works offline. The bundle is about 800 KB, and a change to the editor or to the extension's folding or snippets needs `npm run build`.
