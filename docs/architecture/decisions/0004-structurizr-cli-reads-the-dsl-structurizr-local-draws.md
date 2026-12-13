---
title: "AD-04 structurizr-cli reads the DSL, Structurizr Local draws the views"
type: decision
control: none
status: accepted
---

# AD-04 structurizr-cli reads the DSL, Structurizr Local draws the views

## Context

the Structurizr DSL is large and evolving, and diagrams should look as they do in Structurizr.

## Decision

structurizr-cli exports the DSL to JSON, which techwright reads. Structurizr Local (successor of the retired Structurizr Lite) draws the views in headless Chromium.

## Consequences

no DSL parser to maintain, and identical pictures. Drawing needs Docker and takes seconds to start Local.
