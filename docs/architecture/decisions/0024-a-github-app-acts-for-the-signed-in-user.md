---
title: "AD-24 A GitHub App acts for the signed-in user"
type: decision
control: none
status: accepted
---

# AD-24 A GitHub App acts for the signed-in user

## Context

The server pushes commits, opens pull requests and comments on them. It needs access to the repositories of the
spaces, and each action should show who did it. A personal access token gives broad access to every repository of
its owner, and an OAuth App cannot be limited to chosen repositories.

## Decision

techwright web signs people in through a GitHub App. The App is installed on the repositories it may reach, one by
one. The server acts with each person's user token, so commits, pull requests and comments are theirs. Where a
ruleset requires reviews, the App itself is a bypass actor. It merges a pull request that touches only the docs,
with an installation token made from its private key.

## Consequences

Access is granted repository by repository, and can be taken back on GitHub. Someone who cannot push to a space's
repository through the App is told so, with the admins. A server without the App's key cannot merge where reviews
are required, and says so.
