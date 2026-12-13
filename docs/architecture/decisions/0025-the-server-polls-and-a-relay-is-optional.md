---
title: "AD-25 The server polls, and a relay is optional"
type: decision
control: none
status: accepted
---

# AD-25 The server polls, and a relay is optional

## Context

The server runs on a home network or a VPN, so GitHub cannot send it webhooks. Other people's commits must still
reach the server's open pages soon.

## Decision

The server fetches each remote about once a minute. A relay that forwards only the webhook path, such as a
Cloudflare Tunnel, may send GitHub's push events to `/hooks/github`. Each delivery is checked against the
webhook's secret. With a secret, the server polls every ten minutes as a fallback.

## Consequences

Nothing has to be reachable from the internet. Without a relay, a push takes up to a minute to arrive. With one, it
arrives at once, and only the webhook path is exposed.
