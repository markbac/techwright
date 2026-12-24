---
title: PlantUML
suffix: .puml
summary: UML sequence, class, component, state, activity and use case diagrams
---
```plantuml
@startuml
actor User
participant "Web app" as Web
database Accounts

User -> Web : Sign in
Web -> Accounts : Find the user
Accounts --> Web : Found
alt password matches
  Web --> User : Welcome
else
  Web --> User : Try again
end
@enduml
```

A diagram is between `@startuml` and `@enduml`. `'` starts a comment. `title Some text` gives it a title.

## Sequence

`->` is a call and `-->` a reply. Declare who takes part with `actor`, `participant`, `database` or `queue`. Blocks such as `alt`, `loop` and `opt` finish with `end`. `note right : text` adds a note.

## Class

```plantuml
@startuml
class Device {
  +id : String
  +start()
}
class Sensor {
  +read() : float
}
Device <|-- Sensor
Device "1" *-- "many" Reading
@enduml
```

`<|--` inherits, `*--` owns, `o--` has and `..>` uses. `+` is public, `-` private and `#` protected.

## Component

```plantuml
@startuml
package "Platform" {
  [Ingest] --> [Store]
}
database Readings
[Store] --> Readings
@enduml
```

## State and activity

```plantuml
@startuml
[*] --> Idle
Idle --> Running : start
Running --> Idle : stop
@enduml
```

```plantuml
@startuml
start
:Read the sensor;
if (Too hot?) then (yes)
  :Sound the alarm;
else (no)
endif
stop
@enduml
```

`left to right direction` turns a class or component diagram on its side.
