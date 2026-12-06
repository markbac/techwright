# Sensor node requirements

This space follows the requirements blueprint: one page for each functional requirement (FR-nnn), quality
requirement (QR-nnn) and constraint (CR-nnn). The build writes [[traceability|the traceability page]] beside this
one, with each requirement's status, the C4 elements that meet it and the tests that name it.

## Not yet verified

```query
pages where id and status in [proposed, approved, implemented]
order by id
show id, title, type, status, priority
```

## Must have

```query
pages where priority = must order by id show id, title, status
```
