---
title: techwright user guide
subtitle: Markdown technical documentation to Word, PowerPoint, PDF, HTML and web sites
author: Mark Bacon
status: Draft
owner: markbac
review_due: 2027-06-30
document_number: PD-UG-001
description: How to install techwright, set up a documentation project, write, build, check and publish it.
keywords: [techwright, Markdown, pandoc, documentation]
---

# Introduction

techwright turns Markdown technical documentation into Word documents, PowerPoint decks, PDF, HTML and web sites. It checks the writing, draws diagrams of every common kind, writes and draws C4 architecture documentation from Structurizr models, and imports Word and PowerPoint files into Markdown. One `techwright.yml` describes every document of a project.

This guide is for the people who write and build documentation with techwright. The [requirements](../requirements/00_introduction.md) say what techwright must do, and the [architecture](../architecture/index.md) describes how it does it. techwright builds all three documents itself, from the `techwright.yml` at the root of its repository.

## What techwright does

| Command | What it does |
|---|---|
| `techwright init` | Starts a project: `techwright.yml`, a first document, and optionally a C4 model, templates and a site. `--workflows` writes the GitHub Actions callers |
| `techwright register` | Lists the numbered documents of a folder and checks them against `doc-numbers.yml`; `--add` writes the missing numbers |
| `techwright approve` | Approves a controlled document: suggests the next version from its changes, commits the page and tags the release |
| `techwright releases` | Lists the approved versions of a controlled document, from its release tags |
| `techwright release` | Freezes an approved version: builds it once from its tag, with SHA-256 checksums |
| `techwright ci` | Short answers for the reusable docs workflows of GitHub Actions, such as the folders of a space or the documents due for review |
| `techwright new` | Starts a legacy document, or numbers an existing Markdown file, from `doc-numbers.yml` at the repository root; with `--page`, makes a page of the space's blueprint |
| `techwright build` | Builds every document described in `techwright.yml`, after its generators and, on request, lint, and then the site |
| `techwright docx` | Converts Markdown files to Word |
| `techwright slides` | Converts Markdown files to PowerPoint, or to an HTML deck with `-f html` |
| `techwright lint` | Checks writing style, glossary terms, acronyms, structure, links and project conventions |
| `techwright check` | Checks a project without building it |
| `techwright generate` | Writes the Markdown that the content generators make |
| `techwright diagram` | Draws one diagram or poster block as an SVG, PNG, WebP or PDF file, or every one of a Markdown file |
| `techwright icons` | Downloads, lists and searches the icon packs of poster blocks |
| `techwright stats` | Counts the words, headings, tables, pictures and links of each document |
| `techwright diff` | Compares two versions of documents section by section |
| `techwright c4` | Checks, exports, draws and edits Structurizr workspaces |
| `techwright site` | Makes and builds a web site of the documents with MkDocs or Astro + Starlight |
| `techwright poster` | Builds self-contained HTML posters from Markdown, and prints them to PDF |
| `techwright import` | Converts a Word document or a PowerPoint deck to Markdown |
| `techwright template` | Checks and lists the styles of a Word or PowerPoint template |
| `techwright tools`, `doctor`, `setup` | Builds and checks the tool container, and installs Docker Engine |
| `techwright migrate` | Creates `techwright.yml` from legacy `createdocs` build files |
| `techwright web` | Serves techwright in the browser, for you alone or for a team with accounts and roles |
| `techwright hub` | Indexes the pages of a `techwright web` workspace, for search, backlinks and tasks |

Pandoc writes every output, and it runs in a container with every other tool, so only Python and Docker need installing. The linter reads Markdown with a parser of its own, so code, links and front matter are never checked as prose.

## How the guide is organised

The guide follows Diátaxis: four kinds of page, each for one need. [[coverage|Coverage]] shows which topics have
which kinds.

**Tutorials**, to learn by doing:

1. [Your first document](tutorials/first-document.md): install, start a project, build and lint.
1. [Writing a document](tutorials/writing-a-document.md): a technical document from an outline to a reviewed Word, PDF or HTML file.
1. [Writing a slide deck](tutorials/writing-slides.md): a PowerPoint deck in Markdown, with notes, columns and diagrams.
1. [Writing a poster](tutorials/writing-a-poster.md): a poster from a blank file to a printed page.
1. [Your first space in the browser](tutorials/first-space.md): `techwright web`, live editing and the commits it makes.
1. [Docs as code in a source repository](tutorials/docs-as-code.md): spaces beside the code, checked on every pull request.
1. [A controlled document from draft to release](tutorials/controlled-document.md): change, review, approve and release.

**How-to guides**, to reach one goal:

1. [Install techwright](how-to/install.md): Python, Docker and the tool container.
1. [Import Word and PowerPoint files](how-to/import.md).
1. [Draw and arrange C4 views](how-to/c4.md): Structurizr models, generated chapters and the live editor.
1. [Build a web site](how-to/sites.md) with MkDocs or Astro + Starlight.
1. [Share a server and give roles](how-to/sign-in-and-roles.md).
1. [Start and finish a change](how-to/start-a-change.md).
1. [Review a change](how-to/review.md), by pull request or review file.
1. [Approve and release a document](how-to/approve-and-release.md).
1. [Write a blueprint](how-to/write-a-blueprint.md).
1. [Set up the GitHub workflows](how-to/github-workflows.md), Pages under a sub-path and the webhook relay.
1. [Back up a local-only space](how-to/back-up.md).

**Reference**, to look things up:

1. [Projects](reference/projects.md): `techwright init`, `techwright.yml` and `techwright build`.
1. [Writing](reference/writing.md): the Markdown techwright reads, links, directives, includes, conditions and diagrams.
1. [Front matter fields](reference/front-matter.md): every field, and what reads it.
1. [Outputs](reference/outputs.md): Word, PowerPoint, PDF and HTML, templates and the build report.
1. [Linting](reference/lint.md): the built-in rules, structure rules, markdownlint and Vale.
1. [Generators, the build pipeline and analysis](reference/pipeline.md): content generators, `check`, `stats` and `diff`.
1. [Posters](reference/posters.md): every setting, block and theme of `techwright poster`.
1. [techwright web](reference/web.md): accounts, spaces and roles, notifications, the editor and the server's settings.
1. [Blueprints](reference/blueprints.md): `blueprint.yml`, the shipped blueprints, coverage and the query language.
1. [Document control](reference/document-control.md): levels, fields, the register, the review file and releases.
1. [The reusable workflows](reference/workflows.md): their inputs, the tool image and techwright's own releases.
1. [Legacy build files](reference/legacy.md): `createdocs` build files, document numbers and migration.
1. [The Python API and troubleshooting](reference/api.md): the API, exit statuses and common problems.

**Explanation**, to understand:

1. [How a build works](explanation/builds.md).
1. [Spaces, blueprints and control levels](explanation/spaces.md).
1. [How live editing becomes Git commits](explanation/live-editing.md).
1. [Versions and frozen releases](explanation/versions-and-releases.md).

## The examples

The `examples` folder of the repository is a small project that uses every feature: Markdown sources, a `techwright.yml`, Word, PowerPoint, LaTeX and HTML templates, lint rules and a Structurizr workspace. Its `README.md` says which command makes which output.
