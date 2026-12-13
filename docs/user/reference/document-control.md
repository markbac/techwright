---
title: "Document control"
type: reference
topic: document control
status: Draft
owner: markbac
review_due: 2027-06-30
---

# Document control

Document control says how closely a space's pages are managed. You choose the level for each space. It can be
`none` for personal notes, `light` for team documents or `controlled` for documents that are reviewed and approved.
At `light` and above, lint checks each page's owner, status and review date. A register page lists the numbered
documents, and the server reminds owners when a review is due.

A `controlled` document goes further. It is reviewed in a change, and an approver approves it. Each approved version
gets a release tag and frozen files, and appears in the library.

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
| `release_formats` | What its frozen releases are built as: any of `docx`, `pdf` and `html` |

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

Each repository's `doc-numbers.yml` lists the document numbers given out (see [Legacy build files](legacy.md)).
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

## The life of a controlled document

| Step | In the web page | In Git and GitHub |
|---|---|---|
| Draft | Start a change and edit. Edits are saved as you go | The change's branch, `docs/<space>/<change>` |
| Request review | **Request review…** on the change | A pull request on GitHub. Elsewhere, a review file in the branch |
| Review | Comments in the **Review** tab, against their sections | Pull request review comments, or entries in the review file |
| Approve | **Approve…** on the page | The change is merged, the page's version is set, and the commit is tagged |
| Release | The frozen files, in the library | A GitHub Release with the files, or `releases/<number>/<version>/` |

### Review

**Request review…** is on a change's menu in the file tree. It sets the page's status to `In review` and tells the
space's reviewers.

- **On GitHub**, it opens the change's pull request. This needs the project's remote on GitHub, and you signed in
  with GitHub. Comments are the pull request's review comments, so people can also comment on GitHub itself.
- **Elsewhere**, it starts a review file, `.reviews/<branch>.yml`, in the change's branch. The file is committed
  with the change, and removed when the change is approved and merged. It stays in the history.

The **Review** tab beside the editor shows the comments on the open page. Each one shows its section and the text
it quotes, and has replies and a resolved flag. To comment, select text in the page and choose **Comment on the
selection…**. A comment is anchored to its section and the text it quotes, not to a line number. So it is found
again after the page is edited around it, and **Line** jumps to where it is now.

A review file looks like this:

```yaml
branch: docs/procedures/battery-limits
title: Battery limits
requested_by: Ann Smith <ann@example.com>
requested: 2027-01-12T09:30:00Z
state: open
comments:
  - id: c1
    page: procedures/replace-battery.md
    section: Replace the battery > Remove the old battery
    quote: undo the four screws
    author: Bob Jones <bob@example.com>
    time: 2027-01-12T10:02:00Z
    text: Say which screwdriver.
    resolved: true
    replies:
      - author: Ann Smith <ann@example.com>
        time: 2027-01-12T10:15:00Z
        text: Added: a T10 Torx.
```

### Approve

**Approve…** is on a Markdown page's menu, and in the Review tab. It needs the `approver` role in the space. The
author may approve their own document.

Approve compares the page with its last release, section by section, as [`techwright diff`](pipeline.md) does,
and suggests the next version:

| Level | When |
|---|---|
| `MAJOR` | A section was removed, renamed or moved |
| `MINOR` | A section was added, or a section's text changed by more than wording |
| `PATCH` | Wording only: each changed section changed by at most a quarter of its words, and at most 50 words |

You confirm the level or choose another. A `version` set by hand in the front matter wins, when it is higher than
the last release. The first release is `1.0.0`, or the front matter's version.

Approving does these steps, in order:

1. The change is merged into the project's branch. On GitHub its pull request is squash-merged there, and a comment
   records the approval. Elsewhere the branch is squash-merged on the server. A merge that clashes is refused.
2. The page's `version` and `status: Approved` are set, and the page alone is committed, authored by the approver.
3. The commit is tagged `<document_number>/v<MAJOR.MINOR.PATCH>`, such as `SN-PR-001/v1.2.0`. The tag records who
   approved it, the page's path, the code version it applies to and the level.
4. The branch and the tag are pushed, and a job freezes the release.

The same is done on the command line, without a change or a pull request:

```text
techwright approve docs/procedures/replace-battery.md --dry-run      what it would do, and why
techwright approve docs/procedures/replace-battery.md                approve with the suggested version
techwright approve docs/x.md --level major                           another level
techwright approve docs/x.md --version 2.0.0 --applies-to v3.1.0     a version and code version of your own
techwright releases docs/x.md                                        the approved versions, newest first
```

On GitHub, a pull request's author cannot approve it, so the approval is techwright's Approve. The repository's
branch must therefore not require reviews, except in a source repository (see below).

### The revision history

Nobody keeps a revision history by hand. The `revision-history` generator writes one from the release tags:

```yaml
content:
  generators:
    - type: revision-history
      output: procedures/replace-battery-history.md
      document: procedures/replace-battery.md
```

Each version has a row with its date, who approved it and the code version it applies to. The row also lists the
sections added, changed, renamed, moved and removed since the version before. The build needs the tags, so a CI
checkout must fetch them (`fetch-depth: 0`).

### Frozen releases

The files of an approved version are built once, from its tag, and never built again. So what people downloaded
stays what was approved. After Approve, the server does this in a job. On the command line:

```text
techwright release docs/procedures/replace-battery.md             freeze the latest approved version
techwright release docs/x.md --version 1.1.0 --format pdf         one version, PDF only
techwright release docs/x.md --commit                             and commit the frozen folder
techwright release docs/x.md --verify                             check the files against their checksums
```

The formats are the page's `release_formats`, else `release_formats` of its space in `techwright.yml`, else Word
and PDF. The files are written with `SHA256SUMS` and `release.json` into `releases/<number>/<version>/`.

- **On GitHub**, the server attaches the files and `SHA256SUMS` to a GitHub Release of the tag, and keeps its own copy.
- **Elsewhere**, it commits the folder, authored by the approver, and pushes it.

Freezing a version a second time is refused.

## The library

`/library` (the **Library** link at the top of the web page) lists the approved versions of controlled documents,
with their frozen files and checksums. Drafts stay in the editor. It is behind the same sign-in, and shows a
document only to people who may read its page. A document that is `Superseded` or `Withdrawn` is marked so. The
library works on a phone.

## Docs in a source repository

A source repository keeps its docs in folders beside the code, each folder a space. Its `techwright.yml` names
`spaces:`, and none of them is the whole repository. Document control works the same there, with these differences:

- **Tags**: document tags, such as `SN-PR-001/v1.2.0`, sit beside the code's own tags, such as `v1.2.0`, and never
  clash. A document's `applies_to` is, by default, the latest code tag.
- **Releases**: a document's GitHub Release is not marked as the repository's latest, so the code's release stays
  the latest.
- **Reviews required**: where the default branch's ruleset requires reviews, add the techwright GitHub App to the
  ruleset's bypass list. Give the server the App's id and private key in `TECHWRIGHT_WEB_GITHUB_APP_ID` and
  `TECHWRIGHT_WEB_GITHUB_PRIVATE_KEY` (the path of the `.pem` file). Approve then merges as the App. It does so only
  when the pull request touches nothing but the spaces' folders, `doc-numbers.yml`, `techwright.yml`, `.reviews/`
  and `releases/`. Any other pull request is left to the repository's own rules.
