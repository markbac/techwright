---
title: "AD-26 Attachments sit beside the page"
type: decision
control: none
status: accepted
---

# AD-26 Attachments sit beside the page

## Context

Authors paste and drop pictures and other files into pages. They must move with the page, build in every format and
not swell the repository.

## Decision

A pasted or dropped file goes into an `assets` folder beside the page, under a name not yet taken, and a link to it
goes in at the cursor. A file over 5 MB is committed through Git LFS when Git LFS is installed.

## Consequences

A page and its files are in one folder, so moving the folder keeps the links. Large files stay out of the history
where Git LFS is installed. Without it, they are committed as usual.
