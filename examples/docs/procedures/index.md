---
control: none
---

# Field procedures

This space is under light document control (`control: light` in `techwright.yml`). Each procedure has an owner, a
status and a date for its next review, and lint reports one that is missing or past. The build writes
[[register|the register]] beside this page: each numbered procedure with its version, status, owner and review date,
checked against `doc-numbers.yml`.

## Still in draft

```query
pages where status = draft show title, owner, review_due
```
