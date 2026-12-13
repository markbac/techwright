---
title: "AD-08 Previews are served, not written beside the outputs"
type: decision
control: none
status: accepted
---

# AD-08 Previews are served, not written beside the outputs

## Context

authors want to see a document while they write it. Word and PowerPoint have no live view, and a document open in Word cannot be written. The in-editor Markdown preview cannot draw most diagrams.

## Decision

`--watch` builds an HTML twin of each document with the same pipeline, and keeps it in `.techwright/preview`. It serves the twin with a reload script, added as the page is served. Since extension 2.0, the VS Code extension runs that command, and has no preview of its own. Its old instant preview re-implemented techwright's blocks in JavaScript, and drifted from the build.

## Consequences

the preview shows every diagram exactly as the build draws it, and a document open in Word does not stop it. It is one HTML page: slides are boxes and page breaks are lines, but Word's page layout is not shown. A first build waits for the tool container.
