# {{name}}

The requirements, one page each: functional requirements in `functional/` (FR-nnn), quality requirements in
`quality/` (QR-nnn) and constraints in `constraints/` (CR-nnn). Make one with **New page** in the web editor or with
`techwright new --page functional --title "Title"`, then give it the next free ID. [[traceability|Traceability]] shows where
each is referred to and which tests name it; `techwright generate` writes it.

## Not yet verified

```query
pages where id and status != "verified" and status != "rejected" and status != "withdrawn"
order by id
show id, title, type, status, priority
```
