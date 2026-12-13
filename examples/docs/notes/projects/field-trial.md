---
title: Field trial of firmware 2.0
type: project
status: active
due: 2027-03-31
---

# Field trial of firmware 2.0

## Outcome

Twenty sensor nodes run firmware 2.0 on three farms for six weeks, with fewer than one lost reading in a thousand.
The result decides whether 2.0 goes to every node.

## Tasks

- [x] Choose the three farms
- [ ] Flash twenty nodes with 2.0 on [[test-rig|the test rig]]
- [ ] Commission them with the app
- [ ] Count lost readings each week

## Notes

The Data Buffer keeps readings while the network is down. Lost readings mean the buffer filled: see
[[mqtt-over-tls|MQTT over TLS]] for why a session can take minutes to come back.
