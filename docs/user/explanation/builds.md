---
title: "How a build works"
type: explanation
topic: documents
status: Draft
owner: markbac
review_due: 2027-06-30
---

# How a build works

A document goes from Markdown to Word, PowerPoint, PDF, HTML or a site through the same few steps, with the same
tools everywhere. This page explains the choices behind them.

## Pandoc does the writing

techwright does not write Word or PDF files itself. It prepares the Markdown: it joins the sources, expands includes
and conditions, and draws the diagrams. Pandoc then writes each format, with techwright's filters, and techwright
finishes the Word and PowerPoint files. One converter means one set of rules for every format.

## Every tool in one image

Pandoc, TeX, PlantUML, Mermaid, Chromium, Vale and the rest run in one container image, built from a definition
that ships with techwright. Its tag is a hash of that definition, so the same version of techwright always uses
the same tools, on Linux, on Windows and in CI. The image is pulled by that hash where a registry has it, and built
where it does not.

## Nothing lost quietly

A broken diagram or a failing tool stops the build with the file, the line and the tool's own message. A build
writes only its own files, outputs and caches, so a source is never changed by building it.
