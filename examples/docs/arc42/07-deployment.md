---
title: 7 Deployment
status: draft
---

# 7 Deployment

Every container runs on the one microcontroller of the node, under FreeRTOS. Each container is a FreeRTOS task
with its own stack, and they pass readings through queues. The Firmware Updater writes a new image to the second
slot of flash, and MCUboot swaps the slots at the next start, so a bad image can be rolled back.

[[INCLUDE: generated/deployment.md]]
