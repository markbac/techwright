---
title: Placed drawing (Pikchr)
suffix: .pikchr
summary: Boxes, arrows and text put where you say
---
```pikchr
Node: box "Sensor" "node" rad 8px fit
arrow right 150% "LoRa" above
Hub: ellipse "Gateway" fit
arrow right 150% "HTTPS" above
Cloud: box "Cloud" rad 8px fit
arrow down from Cloud.s
cylinder "Readings" fit
```

Each line draws one thing, after the one before, going right until you say `down`, `left` or `up`. `#` starts a comment.

- **Shapes**: `box`, `circle`, `ellipse`, `oval`, `cylinder`, `diamond`, `file`, `text`, and `arrow`, `line` and `spline`.
- **Text** in quotes, up to five lines. `fit` makes the shape the size of its text.
- **Names**: `Hub: ellipse "Gateway"`, then `arrow from Hub.s to Cloud.w`. The sides are `.n`, `.s`, `.e` and `.w`.
- **Places**: `box at 2cm below Hub` or `with .w at Hub.e`.
- **Looks**: `dashed`, `thick`, `fill lightblue`, `color red`, `rad 8px`. `<->` gives arrowheads both ways.
