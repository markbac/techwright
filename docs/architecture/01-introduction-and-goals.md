---
title: "1 Introduction and goals"
control: none
---

# 1 Introduction and goals

This document describes how techwright meets its [requirements](../requirements/00_introduction.md). It covers what techwright is made of, how a document travels from Markdown to each output, where the tools run, and why it is built this way. It is for maintainers and contributors.

techwright writes chapters 3, 5, 6 and 7 from the Structurizr model in `model/workspace.dsl`, the way any techwright project documents its architecture. They cover the context, containers, components, relationships, deployment, the dynamic views of a build and of a live preview, and the element catalogue. Change the model, not those chapters. `techwright c4 up docs/architecture/model/workspace.dsl` opens it in Structurizr to arrange its views.

## Goals

- **One toolset** for the life of a technical document: start, import, write, check, build and publish.
- **Markdown as the source** of every format, so a document is written once and reviewed as text.
- **Nothing lost quietly**: every warning names what it concerns, and every failure stops with the tool's own message.
- **The same result everywhere**: the same tools, at the same versions, on Linux, Windows and in CI.
- **The user's files are safe**: a build changes no source, and nothing a user wrote is replaced.

The chapters follow arc42. techwright's own documentation is its first docs-as-code case: this folder is the
`architecture` space of the repository, beside the `user` and `requirements` spaces.

## Requirements overview

techwright turns Markdown into Word, PowerPoint, PDF, HTML and web sites, checks the writing and documents C4
models. Its server, `techwright web`, adds live editing of the same files with Git as the store, spaces with roles,
blueprints, and document control from review to frozen release. The
[functional requirements](../requirements/01_functional.md) list each feature, and the
[traceability](../requirements/04_traceability.md) says where each is met.

## Stakeholders

| Who | What they need from the architecture |
|---|---|
| Authors | One toolset from a first draft to a published document, on their own computer or in the browser |
| Reviewers and approvers | A record of what changed, who approved it and which files were released |
| Readers | Documents and sites that read well, and the approved version of a controlled document |
| Maintainers | Where each feature lives, and why it was built that way |
