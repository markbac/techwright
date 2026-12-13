---
title: "AD-09 A poster block is drawn once, and is a picture everywhere else"
type: decision
control: none
status: accepted
---

# AD-09 A poster block is drawn once, and is a picture everywhere else

## Context

posters have many native blocks (charts, scales, shapes, protocol and physics diagrams), and authors want the same blocks in Word, PowerPoint, PDF and sites. Writing each block again for each output would double the work and drift.

## Decision

a block is drawn by one function, which returns its HTML, or its picture alone when it is all SVG. Documents, decks and sites draw it as a picture through the diagram pipeline: the SVG as it is, or the HTML photographed by the container's Chromium. The VS Code preview shows techwright's own `--watch` page, and draws no block itself.

## Consequences

a new block works in every output and in the editor as soon as it is written. In Word and PowerPoint a block made of HTML is a PNG, not editable text. Drawing it needs the tool container.
