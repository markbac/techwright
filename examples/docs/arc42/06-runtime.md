---
title: 6 Runtime
status: draft
---

# 6 Runtime

## A reading

1. The Sensor Driver reads both sensors every minute and stores the reading in the Data Buffer.
1. Every fifteen minutes the Data Buffer hands a batch to the Uplink Client.
1. The Publisher sends the batch over the session the Session Manager keeps open. A batch that fails stays in the
   buffer for the next try.
