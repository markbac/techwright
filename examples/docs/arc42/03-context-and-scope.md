---
title: 3 Context and scope
status: draft
---

# 3 Context and scope

The node talks to the commissioning app over Bluetooth and to the cloud platform over MQTT. People never talk to
it directly. Installers use the commissioning app, which configures a node once,
when it is installed. After that the node only sends: readings go to the cloud platform every fifteen minutes,
and new firmware comes back the same way. Analysts see the readings in the platform, never on the node.

[[INCLUDE: generated/context.md]]
