---
title: ASCII drawing (ditaa)
suffix: .ditaa
summary: Boxes and arrows typed as text, drawn as a picture
---
```ditaa
+----------+     +----------+     +----------+
| cBLU     |     | cGRE     |     | cYEL     |
| Sensor   +---->+ Gateway  +---->+ Cloud    |
|          |     |          |     | {s}      |
+----------+     +----------+     +----------+
```

Draw boxes with `+`, `-` and `|`, and arrows with `>`, `<`, `^` and `v`. Every line has to line up, so use spaces and never tabs. `/` and `\` make round corners, and `=` or `:` in a line makes it dashed.

- **Colours**, inside a box: `cBLU`, `cGRE`, `cYEL`, `cRED`, `cPNK`, `cBLK`, or `c` and three hexadecimal digits, such as `cAAF`.
- **Shapes**, inside a box: `{s}` storage, `{d}` document, `{io}` input or output, `{c}` decision, `{o}` ellipse.

It is drawn as PNG only.
