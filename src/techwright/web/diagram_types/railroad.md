---
title: Syntax diagram (railroad)
suffix: .railroad
summary: The grammar of a command or a language, as tracks to follow
---
```railroad
Diagram
  Sequence
    Terminal "get"
    Optional
      Terminal "--all"
    NonTerminal "name"
    Choice
      Terminal "json"
      Terminal "text"
```

An indented list. `#` starts a comment.

| Write | To get |
|---|---|
| `Terminal "get"` | Text typed as it is |
| `NonTerminal "name"` | Something defined elsewhere |
| `Sequence` | One after the other |
| `Choice` | One of them |
| `Optional` | It, or nothing |
| `OneOrMore`, `ZeroOrMore` | It again and again |
| `Stack` | Parts under each other |
| `Comment "text"` | A note on the track |
