---
title: 4 Solution strategy
status: draft
---

# 4 Solution strategy

- Readings are buffered in flash, so an outage loses nothing (goal 1).
- The radio sleeps between batches, and a TLS session is kept open rather than made for each batch (goal 2).
- MCUboot checks the signature of each image before it runs it (goal 3).
