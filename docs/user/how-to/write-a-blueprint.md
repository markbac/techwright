---
title: "Writing a blueprint"
type: how-to
topic: spaces
status: Draft
owner: markbac
review_due: 2027-06-30
---

# Writing a blueprint

## Before you start

- A space that needs a structure no shipped blueprint gives.
- The [blueprint reference](../reference/blueprints.md), for every key.

## Steps

1. Make a folder for the blueprint, such as `blueprints/ours`, with a `blueprint.yml`.
1. Name its page types, each with a folder, a template and the headings it needs.
1. Add the lint rules and the views it should have, such as a coverage page.
1. Give a space `blueprint: ./blueprints/ours` in `techwright.yml`, then run `techwright lint` and `techwright generate`.

### Writing a blueprint

A blueprint is a folder with a `blueprint.yml`, templates and, if you like, a `skeleton/` folder that `init`
copies into a new space:

```yaml
title: Runbooks
description: Operational pages for the on-call team.
licence: MIT

schema:                  # front matter of every page of the space
  owner: {required: true}
  review_due: {pattern: '^\d{4}-\d{2}-\d{2}$'}

types:
  runbook:
    title: Runbook
    description: What to do when an alert fires.
    folder: runbooks     # new pages go here, and a page here must be a runbook
    template: templates/runbook.md
    schema:
      severity: {required: true, values: [P1, P2, P3]}
    headings: [Symptoms, Checks, Fix, Escalation]

rules: []                # more structure rules, as under lint.structure, for this space only

views:
  coverage: {output: coverage.md, by: type}
  generators:            # more pages to write, as under content.generators; output is below the space
    - type: adr-index
      output: generated/decisions.md
      source: "{space}/decisions"   # {space}: the space's folder, from the project's

numbering: johnny-decimal  # new pages take their category's next ID (optional)

archive: retired         # where Archive moves a page or folder
```

Every key is checked when `techwright.yml` loads, and a mistake is an error that names its place. A template is a
Markdown page. `{{title}}`, `{{date}}`, `{{author}}`, `{{type}}`, `{{name}}` and, with `numbering`, `{{id}}` are filled in, and an HTML comment
on its first lines holds notes about the template that are not copied into the page. Put a `LICENSE` in the
folder if its files are under a licence of their own.

The schema and headings are lint rules of two types, which `lint.structure` accepts too. A `front-matter` rule
lists `fields`, each with `required`, the allowed `values` or a `pattern`. A `required-headings` rule lists
`headings`, which must be in that order unless `order: false`. Any structure rule can name `page_types`, to check
only pages of those types.

Two more rule types check what a page says:

- A `content` rule has `steps: required` (the page needs a numbered list) or `steps: forbidden`. It may also have
  `max_paragraph_words`: a paragraph of prose longer than this is reported, and lists, tables and code are not
  prose. And `required_pattern`: a regular expression a line of the page must match, or a heading with text under
  it.
- A `unique` rule names a front matter `field`. A value of it (or of its list) given to more than one page below the
  rule's folder, or the project, is reported on each, with the others named.

Without `message`, each rule says what it found. With `severity: error` or `info` it is reported at that level;
the Diátaxis checks keep the default, a warning.
