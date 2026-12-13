---
title: "Front matter fields"
type: reference
topic: documents
status: Draft
owner: markbac
review_due: 2027-06-30
---

# Front matter fields

Every field techwright reads from the YAML at the top of a page, and what reads it.

## Document properties

| Field | What it holds | Read by |
|---|---|---|
| `title`, `subtitle` | The title, and the line under it | Every output, the wiki and search |
| `author`, `date` | Who wrote it, and when | Word and PDF properties, title pages |
| `version`, `status` | The document's version and state | Title pages; document control |
| `document_number` | Its number from `doc-numbers.yml` | Document control, the register, releases |
| `description`, `keywords`, `subject`, `category`, `company`, `classification` | Properties of the file | Word properties, the site's metadata |
| `toc_depth` | How deep the contents list goes | Word, PDF and HTML |

The first source of a document gives its properties; `techwright.yml` wins over it. See
[Front matter](writing.md#front-matter).

## Spaces and blueprints

| Field | What it holds | Read by |
|---|---|---|
| `type` | The page's type in its blueprint, such as `how-to` or `decision` | Blueprint lint rules, coverage |
| `topic` | What the page is about | The Diátaxis coverage grid |
| `id` | A requirement's ID, such as `FR-001` | The requirements blueprint, traceability |
| `tags` | Words to find the page by | The wiki's tags and queries |
| `control` | `none` to leave the page out of document control | Document control |

## Document control

| Field | What it holds |
|---|---|
| `owner` | Who keeps the page up to date |
| `approvers` | Who may approve it |
| `review_due` | The date of its next review, `YYYY-MM-DD` |
| `supersedes`, `superseded_by` | The numbers it replaces, or that replaced it |
| `applies_to` | The code version it describes |
| `release_formats` | What its frozen releases are built as |

[Document control](document-control.md#front-matter) says which levels need which fields.

## Posters and decks

A poster's settings, such as `paper` and `byline`, and a deck's, such as `split_level`, can be front matter too. See
[Posters](posters.md) and [Outputs](outputs.md).
