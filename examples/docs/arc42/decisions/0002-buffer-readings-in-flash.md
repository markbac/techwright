---
title: Buffer readings in flash
type: decision
status: accepted
---

# Buffer readings in flash

## Context

The network on a farm can be down for hours. RAM holds only a few minutes of readings.

## Decision

The Data Buffer keeps readings in a ring buffer in flash, big enough for a day, and hands them over in batches.

## Consequences

An outage of up to a day loses nothing. Flash wears, so the buffer spreads its writes over the whole area.
