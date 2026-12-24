---
title: Architecture sketch
suffix: .archt
summary: Systems, components and the links between them, laid out by itself in a hand-drawn style
---
```archt
title "Smart metering"

boundary Meter
  component Firmware
  component Comms module @comms
  Firmware -> @comms: Meter data

system Head end
system Platform
  component Ingest
  component Store
  Ingest -> Store

actor Operator
datastore Readings

@comms -> Head end: DLMS/COSEM
Head end -> Ingest: Events
Store -> Readings
Operator ..> Platform: Alerts
```

Declare the elements, one a line, then the links between them. Indent with spaces to put one inside another. `#` starts a comment.

## Elements

`system`, `component`, `actor`, `datastore` and `boundary`, each followed by its name. `group` keeps elements together without drawing a box.

`component Comms module @comms` gives an ID, so links can say `@comms`.

## Links

| Write | To get |
|---|---|
| `A -> B` | An arrow |
| `A <-> B` | An arrow both ways |
| `A -- B` | A line |
| `A ..> B` | A dashed arrow, for asynchronous or optional |
| `A -> B: HTTPS` | A label |
| `A -> B -> C` | A chain, which cannot have a label |

## Look

```archt
option direction down
option sketch clean
option colors types
style .external [stroke-style: dashed]

actor User
system Web app [fill: blue-1]
system Payments [class: external]

User -> Web app: HTTPS
Web app ..> Payments: async
```

- `option direction down` lays it out from top to bottom.
- `option sketch` is `clean`, `artist` or `cartoon`. `option font` is `hand`, `normal` or `code`.
- `option colors types` colours each kind of element.
- `style system [...]` sets the look of a kind, and `style .name [...]` of every element with `[class: name]`.
- An element or link takes `fill`, `stroke`, `stroke-style`, `rounded`, `opacity`, `font-size` and `text-color` in brackets.
