---
title: "AD-07 The linter has its own Markdown parser"
type: decision
control: none
status: accepted
---

# AD-07 The linter has its own Markdown parser

## Context

lint findings need exact lines and source text, and must skip code, links and front matter reliably.

## Decision

the linter parses with markdown-it-py into techwright's own document model.

## Consequences

precise, fast checks without the container. Two parsers can disagree on edge cases, so the anchor rules are tested against pandoc's own identifiers.
