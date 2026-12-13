---
title: "AD-01 Pandoc is the only renderer"
type: decision
control: none
status: accepted
---

# AD-01 Pandoc is the only renderer

## Context

techwright began with three tools that drew Word and PowerPoint files themselves, each with its own Markdown parser and gaps.

## Decision

pandoc writes every format. techwright prepares its input with Lua filters and finishes Word and PowerPoint files afterwards.

## Consequences

one parser for every output, mature format support, and pandoc's own warnings. Docker is needed for every conversion, and pandoc's behaviour can change between versions, so its version is pinned in `tools.lock`.
