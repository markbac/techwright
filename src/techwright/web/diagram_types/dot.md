---
title: Graphviz
suffix: .dot
summary: Any graph of nodes and edges, laid out by itself
---
```dot
digraph {
  rankdir=LR
  node [shape=box, style="rounded,filled", fillcolor="#e0e7ff", fontname="sans-serif"]

  source -> build -> test
  test -> release [label="passes"]
  test -> source [label="fails", style=dashed]
}
```

`digraph { }` has arrows (`a -> b`), and `graph { }` has lines (`a -- b`). `//` starts a comment.

## Nodes and edges

| Write | To get |
|---|---|
| `a [label="Some text"]` | A node with other text than its name |
| `a [shape=cylinder]` | A shape: `box`, `ellipse`, `circle`, `diamond`, `cylinder`, `note` |
| `a -> b [label="text"]` | A label on an edge |
| `a -> {b c}` | An edge to each |
| `node [...]`, `edge [...]` | Settings for every node or edge after it |

`color`, `fillcolor` (with `style=filled`), `fontcolor`, `style=dashed` and `penwidth` set the look.

## Layout

`rankdir=LR` runs left to right. `{rank=same; a; b}` puts nodes level. A subgraph whose name starts with `cluster` is drawn as a box:

```dot
digraph {
  subgraph cluster_site {
    label="Site"
    sensor -> gateway
  }
  gateway -> cloud
}
```
