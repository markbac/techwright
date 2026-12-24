---
title: Chart (Vega-Lite)
suffix: .vl.json
summary: Bar, line, area and scatter charts, from data written in the file
---
```vega-lite
{
  "title": "Orders by month",
  "data": { "values": [
    { "month": "Jan", "orders": 28 },
    { "month": "Feb", "orders": 41 },
    { "month": "Mar", "orders": 36 },
    { "month": "Apr", "orders": 52 }
  ] },
  "mark": "bar",
  "width": 320,
  "encoding": {
    "x": { "field": "month", "type": "nominal", "sort": null, "title": null },
    "y": { "field": "orders", "type": "quantitative", "title": "Orders" }
  }
}
```

It is JSON: names and text in double quotes, and no comma after the last item.

- `data` holds the rows, under `values`.
- `mark` is what is drawn: `bar`, `line`, `area`, `point`, `arc`, `rect` or `text`.
- `encoding` says which field goes where: `x`, `y`, `color`, `size`, `theta` (for `arc`) or `xOffset` (for bars side by side).

A field's `type` is `quantitative` (a number), `nominal` (a name), `ordinal` (in an order) or `temporal` (a date). `"aggregate": "sum"` adds rows up, and `"bin": true` groups numbers.

```vega-lite
{
  "data": { "values": [
    { "day": "2027-01-01", "site": "A", "kWh": 4 }, { "day": "2027-01-02", "site": "A", "kWh": 7 },
    { "day": "2027-01-01", "site": "B", "kWh": 6 }, { "day": "2027-01-02", "site": "B", "kWh": 5 }
  ] },
  "mark": { "type": "line", "point": true },
  "encoding": {
    "x": { "field": "day", "type": "temporal" },
    "y": { "field": "kWh", "type": "quantitative" },
    "color": { "field": "site", "type": "nominal" }
  }
}
```
