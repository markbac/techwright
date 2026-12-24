---
title: Byte layout (bytefield-svg)
suffix: .edn
summary: The fields of a packet or a register, by their size
---
```bytefield-svg
(def boxes-per-row 8)
(draw-column-headers)
(draw-box "Ver")
(draw-box "Type")
(draw-box "Length" {:span 2})
(draw-box "Sequence number" {:span 4})
(draw-box "Device ID" {:span 8})
(draw-gap "Payload")
(draw-bottom)
```

Each line is a call in brackets. `;` starts a comment.

| Write | To get |
|---|---|
| `(def boxes-per-row 8)` | How many columns, 16 unless it is set |
| `(draw-column-headers)` | The numbers along the top |
| `(draw-box "Text" {:span 2})` | A field, two columns wide |
| `(draw-gap "Payload")` | A field of any length |
| `(draw-bottom)` | The line that closes it, after a gap |

`(defattrs :bg-green {:fill "#d6eadf"})` names a colour, used as `(draw-box "CRC" [:bg-green {:span 4}])`.
