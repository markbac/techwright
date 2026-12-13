# Document control

Document control says how closely a space's pages are managed. You choose the level for each space. It can be
`none` for personal notes, `light` for team documents or `controlled` for documents that are reviewed and approved.
At `light` and above, lint checks each page's owner, status and review date. A register page lists the numbered
documents, and the server reminds owners when a review is due.

This chapter covers the front matter, the `light` level and the register. Review, approval, versions and frozen
releases for `controlled` documents come in later releases.

## Choosing the level

Set `control:` at the top of `techwright.yml` for the project's folder, or under a space:

```yaml
control: light            # every page of the project

spaces:
  procedures:
    path: procedures
    control: controlled   # stricter here
  notes:
    path: notes
    control: none         # and nothing checked here
```

The deepest folder that sets a level wins. A page leaves control with `control: none` in its own front matter,
such as a space's index page. The pages that generators write are never checked.

| Level | For | What it checks |
|---|---|---|
| `none` | Personal notes | Nothing. The default |
| `light` | Team documents | Each page has an `owner` and a `status` from the list below. A `review_due` date that has passed is reported. A document number must be in `doc-numbers.yml` and on one page only |
| `controlled` | Controlled documents | As `light`. Each page also has a `document_number`, its `approvers` and a `review_due` date. A `version` must be `MAJOR.MINOR.PATCH`. A superseded page says what replaced it in `superseded_by` |

## Front matter

These are the fields document control reads:

```yaml
---
title: Pump maintenance
document_number: PC-SP-004
version: 1.2.0
status: Approved
owner: ann
approvers: [bob, carol]
classification: Internal
review_due: 2027-06-30
supersedes: PC-SP-001
applies_to: v3.4.0
---
```

| Field | What it holds |
|---|---|
| `document_number` | The document's number, from `doc-numbers.yml`. `document_id`, `document-number` and `id` are read as the same field. `document_number` is the name to write |
| `version` | The document's own version, `MAJOR.MINOR.PATCH` |
| `status` | One of `Draft`, `In review`, `Approved`, `Superseded` and `Withdrawn`, in any case |
| `owner` | Who keeps the document up to date: a login, a name or an email of a techwright web user |
| `approvers` | Who may approve it: a list, or names separated by commas |
| `classification` | Such as `Internal`. It goes into the Word document's properties, as before |
| `review_due` | The date of the next review, `YYYY-MM-DD` |
| `supersedes`, `superseded_by` | The numbers of the documents this one replaces, or that replaced it |
| `applies_to` | The version of the code the document describes, in a docs-as-code space |

A `Superseded` or `Withdrawn` document is not reviewed again, so its `review_due` date is not checked.

## Lint

Three rules report what document control finds. Each can be turned off or given another severity under `lint.rules`,
like any other rule.

| Rule | Default severity | What it reports |
|---|---|---|
| `DOC015` | warning | A field the level needs is missing, or its value is not allowed |
| `DOC016` | warning | The `review_due` date has passed |
| `DOC017` | warning | A document number that `doc-numbers.yml` does not list. Two pages with the same number are always an error |

## The register

Each repository's `doc-numbers.yml` lists the document numbers given out (see [Legacy build files](10_legacy.md)).
`techwright register` lists the numbered documents of a folder and checks them against it:

```text
techwright register                  the numbered documents here and below, and the problems
techwright register docs --add       also write the numbers the register does not list into it
techwright register --format json    for a script
```

It reports four kinds of problem:

- A number the register does not list.
- A number on two pages.
- A number the register gives to two files.
- A register entry for a Markdown file that is gone, or whose front matter has another number.

`--add` writes the missing numbers into the register, and makes the register if there is none. The exit status is 1
when there are problems, so CI can run it.

The `register` generator writes the same list as a page:

```yaml
content:
  generators:
    - type: register
      output: procedures/register.md
      source: procedures      # default: the project's folder
      problems: true          # list the problems under the table (the default)
```

The page has a row for each numbered document, with its number, title, version, status, owner and review date.
A date that has passed is marked overdue.

## On the server

`techwright web` reads every project of its workspace once a day, at 8 in the morning local time, and once when it
starts:

- **Review reminders**: the owner of a document due for review within 14 days, or overdue, is told in the web page
  and by ntfy. The owner in the front matter is matched to a user by login, name or email. A reminder is not repeated
  while the last one is unread.
- **Numbers in two repositories**: each repository's register keeps its own numbers apart, but not from another
  repository's. When pages of two projects use the same number, the admins are told.
