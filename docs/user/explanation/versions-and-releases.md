---
title: "Versions and frozen releases"
type: explanation
topic: document control
status: Draft
owner: markbac
review_due: 2027-06-30
---

# Versions and frozen releases

An approved document has a version, a record of who approved it, and files that never change. All of it is kept in
Git, so a clone of the repository has the whole history without the server.

## A version is the document's own

A document's version, `MAJOR.MINOR.PATCH`, belongs to the document, not to the code it describes. The level is
suggested from what changed, section by section. A removed or renamed section is major. A new or rewritten section
is minor, and wording alone is a patch. The approver confirms it, because only a person can judge whether a change
matters to the reader.

## The approval is a tag

Approving tags the commit `<number>/v<version>`. The tag holds who approved it, the page, the code version it
applies to and the level. The revision history, the list of releases and the library are all read back from the
tags. Nothing else keeps a list, so nothing can disagree with the tags.

## Frozen files

Each approved version is built once, from its tag, into the formats chosen for it. The files are kept with their
SHA-256 checksums, on a GitHub Release or in the repository. They are never built again, so a reader always gets the
same files that were approved, even after the tools have changed.
