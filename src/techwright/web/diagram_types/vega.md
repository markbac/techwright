---
title: Chart (Vega)
suffix: .vg.json
summary: A chart with every scale, axis and mark set by hand, when Vega-Lite is not enough
---
```vega
{
  "width": 300,
  "height": 160,
  "padding": 5,
  "data": [{ "name": "table", "values": [
    { "x": "A", "y": 28 }, { "x": "B", "y": 55 }, { "x": "C", "y": 43 }
  ] }],
  "scales": [
    { "name": "x", "type": "band", "domain": { "data": "table", "field": "x" }, "range": "width", "padding": 0.1 },
    { "name": "y", "domain": { "data": "table", "field": "y" }, "nice": true, "range": "height" }
  ],
  "axes": [
    { "orient": "bottom", "scale": "x" },
    { "orient": "left", "scale": "y" }
  ],
  "marks": [{
    "type": "rect",
    "from": { "data": "table" },
    "encode": { "enter": {
      "x": { "scale": "x", "field": "x" },
      "width": { "scale": "x", "band": 1 },
      "y": { "scale": "y", "field": "y" },
      "y2": { "scale": "y", "value": 0 },
      "fill": { "value": "#4f46e5" }
    } }
  }]
}
```

For most charts, use Vega-Lite: it is much shorter. Vega is JSON too.

- `data` is a list of named tables.
- `scales` turn values into positions or colours. `type` is `linear`, `band`, `point`, `time`, `log` or `ordinal`.
- `axes` and `legends` show a scale.
- `marks` are what is drawn: `rect`, `line`, `area`, `symbol`, `arc`, `rule` or `text`. `encode` sets each one's position and look, from a `field` or a fixed `value`.
