---
title: Timing diagram (WaveDrom)
suffix: .wavedrom.json
summary: Digital signals and how they line up in time
---
```wavedrom
{ "signal": [
  { "name": "clk",  "wave": "p......" },
  { "name": "req",  "wave": "0.1..0." },
  { "name": "data", "wave": "x..34.x", "data": ["ADDR", "DATA"] },
  { "name": "ack",  "wave": "0...10." }
],
  "head": { "text": "A bus read" }
}
```

`signal` is the list of lines. In `wave`, each character is one clock:

| Character | Means |
|---|---|
| `p`, `n` | A clock, rising or falling edge first. `P` and `N` add an arrow |
| `0`, `1` | Low, high |
| `.` | As the one before |
| `x`, `z` | Unknown, not driven |
| `=`, `2` to `9` | A value, in different colours. Its text comes from `data` |
| `\|` | A gap |

`{}` leaves an empty line. `["Group", {...}, {...}]` puts signals in a group. `"config": { "hscale": 2 }` makes it wider.

An arrow joins two points named in `node`:

```wavedrom
{ "signal": [
  { "name": "req", "wave": "01..0.", "node": ".a" },
  { "name": "ack", "wave": "0..1.0", "node": "...b" }
],
  "edge": ["a~>b 20 ns"]
}
```
