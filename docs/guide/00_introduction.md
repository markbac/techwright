---
title: techwright user guide
subtitle: Markdown technical documentation to Word, PowerPoint, PDF, HTML and web sites
author: Mark Bacon
version: "0.1"
status: Draft
document_number: PD-UG-001
description: How to install techwright, set up a documentation project, write, build, check and publish it.
keywords: [techwright, Markdown, pandoc, documentation]
---

# Introduction

techwright turns Markdown technical documentation into Word documents, PowerPoint decks, PDF, HTML and web sites. It checks the writing, draws diagrams of every common kind, writes and draws C4 architecture documentation from Structurizr models, and imports Word and PowerPoint files into Markdown. One `techwright.yml` describes every document of a project.

This guide is for the people who write and build documentation with techwright. The [requirements](../requirements/00_introduction.md) say what techwright must do, and the [architecture](../architecture/00_introduction.md) describes how it does it. techwright builds all three documents itself, from the `techwright.yml` at the root of its repository.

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

1. [Installation](01_install.md): Python, Docker and the tool container.
1. [Projects](02_projects.md): `techwright init`, `techwright.yml` and `techwright build`.
1. [Writing](03_writing.md): the Markdown techwright reads, callouts, captions, includes, conditions, variables and diagrams.
1. [Outputs](04_outputs.md): Word, PowerPoint, PDF and HTML, templates and the build report.
1. [Importing](05_import.md): Word documents and PowerPoint decks to Markdown.
1. [C4 architecture](06_c4.md): Structurizr models, generated chapters and the live editor.
1. [Linting](07_lint.md): the built-in rules, structure rules, markdownlint and Vale.
1. [Web sites](08_sites.md): MkDocs and Astro + Starlight.
1. [Reference](09_reference.md): the Python API, exit statuses and troubleshooting.
1. [Legacy build files](10_legacy.md): `createdocs` build files, new documents, document numbers and migration.
1. [Generators, the build pipeline and analysis](11_pipeline.md): content generators, what `techwright build` runs, and `check`, `stats` and `diff`.
1. [Posters](12_posters.md): every setting, block and theme of `techwright poster`.
1. [Writing a poster](13_writing_posters.md): a poster from a blank file to a printed page.
1. [Writing a document](14_writing_documents.md): a technical document from an outline to a reviewed Word, PDF or HTML file.
1. [Writing a slide deck](15_writing_slides.md): a PowerPoint deck in Markdown, with notes, columns and diagrams.
1. [techwright web](16_web.md): techwright in the browser: accounts, spaces and roles, notifications, the editor and GitHub sign-in.
1. [Blueprints](17_blueprints.md): the structure of a space: page types, templates, checks and coverage, with Diátaxis and PARA.
1. [Document control](18_document_control.md): owners, status and review dates checked per space, the document register and review reminders.
1. [GitHub Actions](19_actions.md): the reusable docs workflows, the tool image from the GitHub Container Registry, and webhooks through a relay.

## The examples

The `examples` folder of the repository is a small project that uses every feature: Markdown sources, a `techwright.yml`, Word, PowerPoint, LaTeX and HTML templates, lint rules and a Structurizr workspace. Its `README.md` says which command makes which output.
