---
title: "AD-28 Notifications in the page and by ntfy"
type: decision
control: none
status: accepted
---

# AD-28 Notifications in the page and by ntfy

## Context

People need to know when a role is given, a job finishes, a review is requested or a document is due for review.
Email needs a mail server and credentials that a home server may not have.

## Decision

Notifications are shown in the page, as unread items under the bell. They are also sent to an ntfy topic that each
person chooses, to the public server or one of the team's own. There is no email.

## Consequences

Notifications reach a phone with nothing to set up on the server. A topic is private only by being hard to guess,
so a notification says what happened and links to the page, and holds nothing secret.
