---
title: "AD-12 Icon packs are downloaded once and checked, not kept in the repository"
type: decision
control: none
status: accepted
---

# AD-12 Icon packs are downloaded once and checked, not kept in the repository

## Context

poster blocks and Mermaid diagrams need the same icons. The packs are several MB each, and their licences differ.

## Decision

the tool image installs the Iconify packs pinned in `package.json`. The host downloads the same versions from the npm registry on first use, checks each against a SHA-256 in `icons.py`, and caches it.

## Consequences

an icon looks the same in a block and a diagram, and a poster without icons downloads nothing. An offline machine needs the cache copied across. The build report lists the icons each poster uses, with their licences.
