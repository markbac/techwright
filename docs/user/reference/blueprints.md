---
title: "Blueprints"
type: reference
topic: spaces
status: Draft
owner: markbac
review_due: 2027-06-30
---

# Blueprints

A blueprint gives a space a structure: the kinds of page it holds, a template for each, and the front matter and
headings each kind needs. It can also add a page that shows what is written and what is missing. It is a folder of plain files.
Five come with techwright (Diátaxis, PARA, arc42, requirements and Johnny.Decimal), and you can write your own.

## Using a blueprint

Name the blueprint in the space's `techwright.yml`:

```yaml
blueprint: diataxis   # for this file's folder
```

Or give a space named under `spaces:` a blueprint of its own:

```yaml
spaces:
  userdocs:
    path: userdocs
    blueprint: diataxis
  notes:
    path: notes
    blueprint: ./blueprints/ours   # a folder of your own, relative to this file
```

To start a new project with one, run `techwright init --blueprint diataxis`. It writes the skeleton pages, the
folders of the page types and `blueprint:` in `techwright.yml`. In `techwright web`, **New project** offers the
blueprints too, and **Use a blueprint…** on a folder gives an existing one a blueprint, keeping the files that are
already there. That is how a personal space (`@you`) gets PARA.

A blueprint then does four things:

- `techwright lint` checks the pages of the space, and only those, against its rules.
- `techwright build` (and `techwright generate`) writes its coverage page and the other pages it generates.
- **New page of type…** in the web editor's menu, or `techwright new --page TYPE --title "…"` in a folder of the
  space, makes a page from a template, in the type's folder.
- **Archive** in the web editor's menu moves a page or folder to the blueprint's archive folder, if it has one.
  The links that would no longer find it are changed.

## Diátaxis

Diátaxis splits documentation by what the reader needs:

| Type | For | Folder | Needs the headings |
|---|---|---|---|
| `tutorial` | learning by doing | `tutorials/` | What you will build, Steps |
| `how-to` | reaching one goal | `how-to/` | Before you start, Steps |
| `reference` | looking things up | `reference/` | |
| `explanation` | understanding | `explanation/` | |

Every page has `type:` in its front matter, and may have `topic:`, `status:` (`draft`, `stub`, `review` or
`published`), `owner:` and `review_due:` (a date). A page in a type's folder must be of that type. The coverage page,
`coverage.md`, is a grid of topics by type, so a topic with a how-to guide but no reference shows its gap.

Lint also warns when a page does not read like its kind. These are heuristics, to read and judge, not errors:

| Rule | Warns when |
|---|---|
| `diataxis/how-to/steps` | a how-to guide has no numbered list of steps |
| `diataxis/tutorial/outcome` | a tutorial does not say what the reader will have (text under *What you will build*, or "By the end, you will…") |
| `diataxis/reference/prose` | a paragraph of reference runs past 80 words: facts read better in a list or table |
| `diataxis/explanation/steps` | an explanation has numbered steps, which belong in a how-to guide or tutorial |

The Diátaxis blueprint is based on Diátaxis by Daniele Procida (<https://diataxis.fr/>) and, unlike techwright,
is under the Creative Commons Attribution-ShareAlike 4.0 licence. Its guidance and that attribution are in the
notes at the top of each template. The notes are not copied into a new page, so the pages you write are yours alone.

## PARA

PARA is for personal notes: `projects/` (work with a goal and an end), `areas/` (what you look after, with no
end), `resources/` (topics of interest) and `archive/`. A project needs `status:` (`active`, `on-hold` or
`done`), a `due:` date if it has one, and the headings Outcome and Tasks; its tasks join the task list of the
web editor. When a project is done, **Archive** moves it to `archive/` and keeps the links to it working.

## arc42

arc42 describes the architecture of a system in twelve chapters, from its goals and constraints to its risks and
glossary. `techwright init --blueprint arc42` writes the chapters (`01-introduction-and-goals.md` to
`12-glossary.md`), a C4 model in `model/workspace.dsl`, a first decision record in `decisions/` and `glossary.yml`.
Five chapters hold pages that the build writes, each with `[[INCLUDE: generated/…]]`:

| Chapter | Includes | Written by |
|---|---|---|
| 3 Context and scope | `generated/context.md` | the `c4` generator, level `context` |
| 5 Building blocks | `generated/building-blocks.md` | the `c4` generator, levels `containers` and `components` |
| 7 Deployment | `generated/deployment.md` | the `c4` generator, level `deployment` |
| 9 Architecture decisions | `generated/decisions.md` | `adr-index`, of `decisions/` |
| 12 Glossary | `generated/glossary.md` | `glossary`, of `glossary.yml` |

So the chapters follow the model: change `workspace.dsl` and build. The views are drawn by the tool container, as for any C4 work. **New page of type…** *Architecture decision* makes a record with the headings Context, Decision and Consequences; begin its file name with its number so chapter 9 lists it in order.

The coverage page says which chapters are written, stubs, empty or missing. Until a generator has run, lint does not report an include of its page, or a link to it, as missing.

The arc42 blueprint is based on the arc42 template by Dr. Peter Hruschka and Dr. Gernot Starke
(<https://arc42.org/>) and is under the Creative Commons Attribution-ShareAlike 4.0 licence, like Diátaxis. The
chapter guidance is techwright's own wording, in an HTML comment under each chapter heading.

## Requirements

One page for each requirement, of three types:

| Type | Folder | ID | Needs the headings |
|---|---|---|---|
| `functional` | `functional/` | `FR-001` | Requirement, Acceptance criteria |
| `quality` | `quality/` | `QR-001` | Requirement, Measure |
| `constraint` | `constraints/` | `CR-001` | Constraint, Reason |

A requirement's front matter has its `id`, a `status` (`proposed`, `approved`, `implemented`, `verified`,
`rejected` or `withdrawn`), a `priority` (`must`, `should`, `could` or `wont`) and the arc42 `chapter` (1 to 12) that
describes how it is met. Links such as `[[c4:shop.orders]]` (DSL identifiers) in its text name the C4 elements that meet it. Lint
reports an ID given to more than one page.

`traceability.md` lists every requirement with where it is defined, its type, status, priority, chapter and
elements, every page that refers to it and every test that names it (in `tests/`: `.py`, `.feature`, `.robot`,
`.js` and `.ts` files). It begins with a count by status and the requirements that no test names yet. To look for
tests elsewhere, add a `requirements` generator with the same `output` under `content.generators`, which then takes
the blueprint's place.

## Johnny.Decimal

Johnny.Decimal gives every page a short ID that says where it is. A space has at most ten **areas**, folders named for their range of categories (`10-19 Finance`), each with at most ten **categories** (`11 Contracts`), each holding pages with an ID (`11.04 Office lease.md`, `id: "11.04"`). Make a page in a category's folder, with **New page of type…** or `techwright new --page note --title "Office lease"`.

It is named and given the category's next ID. The ID is recorded at once in `doc-numbers.yml`, under `ids`, apart from document numbers. Commit the register with the page so that two people cannot take the same ID without a merge conflict. Lint reports an ID given to two pages, and the index page lists every page by ID with a query.

Johnny.Decimal is Johnny Noble's system (<https://johnnydecimal.com/>); techwright's blueprint is its own wording,
under techwright's licence.

## Coverage

The `coverage` generator writes the coverage page. A blueprint's `views` add it on their own, and you can list one
under `content.generators` like any other generator:

```yaml
content:
  generators:
    - type: coverage
      output: design/coverage.md
      source: design            # the folder to look in (default: the project)
      by: chapters              # or type: topics by page type
      chapters: [01_introduction.md, 02_constraints.md, 03_context.md]
```

Each page is **written**, a **stub** (fewer than `stub_words` words, 30 by default, or `status: stub`), **empty**
(nothing but front matter, headings and comments) or **missing**. `by: type` makes the grid of topics (`topic:`,
or the field `topic` names) by page `types`.

## Queries

A ```` ```query ```` fence on any page becomes a table of the pages or tasks it asks for, in the web editor's preview
and in every document and site:

````markdown
```query
pages from "how-to" where status != "published" and review_due < today+30
order by review_due
show title, owner, status, review_due
```
````

- `pages` are the Markdown pages of the space, but not those of a space inside it; `tasks` are their `- [ ]`
  lines, with `due:2027-01-31`. The spaces a project inside another names are spaces too, for links and queries alike.
- `from "folder"` looks only in that folder, relative to the page.
- `where` compares a field (on the left) with a value: `=`, `!=`, `<`, `<=`, `>`, `>=`, `contains` (a word of a
  text, or an item of a list) and `in [a, b]`, joined by `and`, `or` and `not` with brackets. A field alone is true
  when the page has it. Values are text (in quotes, or a word without them), numbers, dates, `today`, `today+7`,
  `today-30`, `true` and `false`. Text compares without regard to case, and a page without the field equals nothing,
  so `status != "published"` takes in pages with no status.
- `order by` takes fields, each `asc` or `desc`; pages without the field come last. `limit 10` keeps the first ten.
- `show` names the columns. A page's fields are its front matter and `title`, `path`, `name` and `folder`; a task's
  are `text`, `done`, `due`, `page`, `path` and `line`. The `title`, `page` and `path` columns link to the page.

A line starting with `#` is a comment. A query that cannot be read shows what is wrong in its place, and lint reports
it (`DOC004`).
