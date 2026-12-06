---
id: FR-001
title: Keep readings while the network is down
type: functional
status: verified
priority: must
chapter: "5"
---

# Keep readings while the network is down

## Requirement

The sensor node shall keep every reading taken while it cannot reach the cloud platform, in the
[[c4:buffer]], and publish them, oldest first, through the [[c4:uplink]] when the network is back.

## Acceptance criteria

1. With the network down for one hour, no reading is lost.
2. When the network is back, the readings are published in the order they were taken.
