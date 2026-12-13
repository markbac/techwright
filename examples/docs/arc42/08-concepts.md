---
title: 8 Cross-cutting concepts
status: draft
---

# 8 Cross-cutting concepts

## Power

Every task sleeps until its timer or a queue wakes it. The radio is on only while a batch is sent.

## Errors

A failed step is retried on the next cycle, never in a loop. Each failure is counted, and the counts go with the
next batch.
