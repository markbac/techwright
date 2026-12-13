---
title: "AD-06 Sites are orchestrated, not replaced"
type: decision
control: none
status: accepted
---

# AD-06 Sites are orchestrated, not replaced

## Context

teams already use MkDocs or Starlight, with their own themes and plugins.

## Decision

techwright writes pages and a navigation file of its own, and runs the site's tool. It never edits the site's configuration, and an engine adapter holds everything engine-specific.

## Consequences

an existing site keeps its look, and adding an engine is one class. The site's configuration must take in techwright's navigation file, and `techwright site generate` says so when it does not.
