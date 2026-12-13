---
title: "AD-11 An HTML deck is drawn by the poster engine, not by pandoc"
type: decision
control: none
status: accepted
---

# AD-11 An HTML deck is drawn by the poster engine, not by pandoc

## Context

a deck for a screen, the web or a PDF handout needs no PowerPoint. Marp would add a second slide syntax, and pandoc's HTML slides cannot show poster blocks as they are.

## Decision

`deck.py` splits the deck's Markdown into slides as pandoc's PowerPoint writer does. It draws each slide with the poster engine, in a poster theme, with its own script for navigation and the presenter view. Chromium prints its PDF.

## Consequences

one Markdown file makes an editable PowerPoint deck and an HTML deck that match. Blocks stay sharp HTML on a slide, and the deck is one file. A slide that overflows is shown and named, not shrunk.
