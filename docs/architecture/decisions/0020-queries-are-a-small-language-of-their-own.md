---
title: "AD-20 Queries are a small language of their own, and blueprints reach further only through generators and rules"
type: decision
control: none
status: accepted
---

# AD-20 Queries are a small language of their own, and blueprints reach further only through generators and rules

## Context

phase 4 asked for lists of pages by their front matter and checks of what a kind of page is like. It also asked for arc42 chapters that hold views of the C4 model, requirements traced to tests, and Johnny.Decimal IDs. Each could have been code in a blueprint, but blueprints run no code ([AD-18](0018-a-blueprint-is-a-folder-of-plain-files.md)). And a query language that ran expressions would run whatever a page held.

## Decision

`query.py` parses a ```` ```query ```` fence into a fixed shape (source, folder, condition, order, limit, columns) and evaluates it over front matter. It runs no code and reads only the space it is in. It is expanded with the directives, so the preview, documents and sites show the same table. Blueprints gained `views.generators` (the existing generators, with `{space}`), two rule types (`content` and `unique`) and one setting, `numbering: johnny-decimal`. Johnny.Decimal IDs are given at the time the page is made and recorded in `doc-numbers.yml` under `ids`, apart from document numbers. The `c4` generator writes chosen levels of the model as one page without front matter, for a chapter to include.

## Consequences

arc42, requirements and Johnny.Decimal are plain-file blueprints like Diátaxis and PARA, and their checks work without a blueprint under `lint.structure`. A query cannot reach other spaces or compute values: what it cannot say needs a generator. Diátaxis checks are heuristics, warnings to read, not proof. Two people giving out an ID at once meet as a merge conflict in the register, as document numbers do. The arc42 blueprint is CC BY-SA 4.0 like Diátaxis; pages made from it carry its chapter titles but none of its guidance text.
