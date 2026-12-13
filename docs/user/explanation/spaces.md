---
title: "Spaces, blueprints and control levels"
type: explanation
topic: spaces
status: Draft
owner: markbac
review_due: 2027-06-30
---

# Spaces, blueprints and control levels

A space answers three questions about a set of pages: who may do what, what shape the pages take, and how closely
they are managed. Each answer is a setting of its own, so they can be mixed.

## A space is a set of folders

The unit is a folder, not a repository. A project folder is a space, and its `techwright.yml` can make folders of it
spaces of their own. So a team's docs repository can be one space, and a source repository can hold several beside
its code, such as a user guide and an architecture. Roles belong to the space, so the people who may approve the
architecture need not be the people who write the guide.

## A blueprint is shape, not code

A blueprint names the kinds of page a space holds, such as tutorials and how-to guides, or the twelve chapters of
arc42. It gives each kind a template and the headings it needs, and adds pages that are written for you, such as a
coverage grid. It is a folder of plain files that configures what techwright already does: lint rules, templates and
generators. A space without one still works; it is only less guided.

## A control level is how closely

Personal notes need no control. Team documents need an owner and a status, so someone keeps them up to date. A
controlled document needs a number, approvers and a review date, because others rely on its exact wording. The level
is set per folder, so a space of notes and a space of procedures can sit side by side. Lint enforces it, so the
same checks run in the editor, on the command line and in CI.

## Why they are separate

A user guide may follow Diátaxis under light control, and an architecture arc42 under full control. Keeping the
three apart lets each space choose, without a kind of space for every mix.
