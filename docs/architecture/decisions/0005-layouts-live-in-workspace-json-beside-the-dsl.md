---
title: "AD-05 Layouts live in the JSON file beside the DSL"
type: decision
control: none
status: accepted
---

# AD-05 Layouts live in `workspace.json` beside the DSL

## Context

authors arrange C4 views by hand in Structurizr, and the arrangement must survive edits to the model and reach the documents.

## Decision

`techwright c4 up` gives Local the project folder, so it saves layouts to `workspace.json` beside the `.dsl`, and builds take that file with the DSL. The DSL cannot hold manual positions.

## Consequences

two files describe one workspace, and both belong in Git. Builds work on a copy, so they never write either file.
