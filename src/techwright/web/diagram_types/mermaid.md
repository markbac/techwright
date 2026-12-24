---
title: Mermaid
suffix: .mmd
summary: Flowcharts, sequence, state, class and entity diagrams, Gantt charts and more
---
```mermaid
flowchart LR
  A[Order received] --> B{In stock?}
  B -- Yes --> C[Pick items]
  B -- No --> D[Order from supplier]
  D --> C
  C --> E([Shipped])
```

The first line says which kind of diagram it is. `%%` starts a comment.

## Flowchart

`flowchart LR` runs left to right, and `TD` from the top down.

| Write | To get |
|---|---|
| `A[Text]`, `A(Text)`, `A([Text])` | A box, a rounded box, a pill |
| `A{Text}`, `A[(Text)]`, `A((Text))` | A decision, a database, a circle |
| `A --> B`, `A --- B` | An arrow, a line |
| `A -.-> B`, `A ==> B` | A dotted arrow, a thick arrow |
| `A -- text --> B` | A label |
| `subgraph Name` to `end` | A box round some of it |

## Sequence

```mermaid
sequenceDiagram
  participant U as User
  participant S as Server
  U->>S: Sign in
  alt Password matches
    S-->>U: Welcome
  else It does not
    S-->>U: Try again
  end
  Note over U,S: The session lasts 30 days
```

`->>` is a call and `-->>` a reply. `loop`, `alt`, `opt` and `par` blocks finish with `end`.

## State

```mermaid
stateDiagram-v2
  [*] --> Idle
  Idle --> Running: start
  Running --> Idle: stop
  Running --> [*]: fail
```

## Class and entity

```mermaid
classDiagram
  Device <|-- Sensor
  Device : +String id
  Sensor : +read() float
```

```mermaid
erDiagram
  CUSTOMER ||--o{ ORDER : places
  ORDER ||--|{ LINE : contains
```

## Gantt

```mermaid
gantt
  title Release
  dateFormat YYYY-MM-DD
  section Build
  Write it :a, 2027-01-04, 5d
  Test it  :after a, 3d
```

Others are `pie`, `mindmap`, `timeline`, `journey`, `gitGraph`, `quadrantChart` and `architecture-beta`.
