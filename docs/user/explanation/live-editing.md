---
title: "How live editing becomes Git commits"
type: explanation
topic: web
status: Draft
owner: markbac
review_due: 2027-06-30
---

# How live editing becomes Git commits

Several people can type in the same page at once, and the result is ordinary commits in an ordinary repository. This
page explains how.

## One shared document per open file

When the first person opens a file, the server loads it into a Yjs document in memory. Everyone who opens the file
edits that one document, and each edit is sent to the others' editors at once. Yjs merges edits typed at the same
moment without a conflict, so there is no locking and no "someone else is editing" message.

## The file stays the store

When the edits go quiet, the server writes the document back to its file. The file, not the database, is the
record: close the server and the files are all there, readable by any tool. The server keeps only people, roles and
notifications in its own database.

## Commits when the edits go quiet

About two minutes after the last edit, or when someone leaves the page, the files edited are committed. The person
who edited most is the author, and the others are named with `Co-authored-by:`. Only the files edited through the
page are committed, so code changed by other means is left alone. The commit is then pushed, and history is never
rewritten.

## Other people's commits

The server fetches each remote about once a minute and brings in what others pushed. When both sides changed, it
merges them. A merge that clashes is left undone, and the people who edited there are told, so no one's work is lost
in a merge they did not see.
