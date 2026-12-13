---
title: 5 Building blocks
status: draft
---

# 5 Building blocks

The node has four containers. The Uplink Client is the only one that talks to the network. The Sensor Driver
and the Data Buffer know nothing of the network, so they are tested on the rig without one. The Firmware Updater
is apart from the rest: it runs only when the platform offers a new image, and the boot loader checks the image
before it starts.

[[INCLUDE: generated/building-blocks.md]]
