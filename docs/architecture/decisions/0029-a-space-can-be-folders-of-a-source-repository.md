---
title: "AD-29 A space can be folders of a source repository"
type: decision
control: none
status: accepted
---

# AD-29 A space can be folders of a source repository

## Context

Design documents and user guides often belong beside the code they describe, reviewed in the same repository.
A separate docs repository drifts from the code.

## Decision

A space need not be a repository of its own. `spaces:` in a repository's `techwright.yml` names folders, each a
space with its own roles, blueprint and control. A source repository can hold several, such as `docs/user` and
`docs/architecture`. The web editor can clone only those folders. Document tags sit beside the code's tags,
and a document's `applies_to` defaults to the latest code tag.

## Consequences

Docs and code are versioned together, and the docs workflows run only on changes to the docs folders. Approve
merges a pull request only when it touches nothing but the docs. techwright's own repository works this way.
