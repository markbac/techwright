---
title: "AD-18 A blueprint is a folder of plain files that configures what techwright already does"
type: decision
control: none
status: accepted
---

# AD-18 A blueprint is a folder of plain files that configures what techwright already does

## Context

spaces need a structure (page types, templates, required front matter and headings, a view of what is missing), and teams want to write their own. Shipped blueprints may be based on other people's work under other licences, such as Diátaxis under CC BY-SA 4.0.

## Decision

a blueprint is a folder with `blueprint.yml`, templates and a skeleton, named by `blueprint:` in `techwright.yml`. It runs no code. Its schema and headings become structure rules of two new types (`front-matter` and `required-headings`), limited to its space's folder. Its coverage view becomes a `coverage` generator, and its types drive `init --blueprint` and "New page of type" in the web editor. Each shipped blueprint folder has its own `LICENSE`. A template's guidance and attribution are in a leading HTML comment that is not copied into new pages.

## Consequences

a blueprint is checked like the rest of the configuration and can be written without Python. The same rules work under `lint.structure` without a blueprint. The Diátaxis files stay under CC BY-SA 4.0 beside techwright's MIT code, and pages made from them carry none of their text but headings and front matter. Checks that need more than fields and headings (numbered steps in a how-to, prose in reference) wait for phase 4.
