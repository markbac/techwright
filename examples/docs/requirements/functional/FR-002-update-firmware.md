---
id: FR-002
title: Update the firmware over the air
type: functional
status: approved
priority: should
chapter: "7"
---

# Update the firmware over the air

## Requirement

The [[c4:updater]] shall download a new firmware image, check its signature, and install it at the next restart,
keeping the old image to go back to if the new one does not start. It must keep to CR-001.

## Acceptance criteria

1. An image with a bad signature is not installed.
2. An image that does not start is replaced by the old one at the next restart.
