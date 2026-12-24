---
title: BPMN process
suffix: .bpmnt
summary: A business process with pools, lanes, gateways and messages, written in the order it happens
---
```bpmnt
title "Order fulfilment"

pool Customer
  start Need product
  send Place order ~> Receive order
  receive Confirmation
  end Done

pool Company
  lane Sales
  start message Receive order
  xor In stock?
    yes:
      lane Warehouse
      task Pick items
    no:
      task Order from supplier
  lane Warehouse
  task Ship parcel
  send Send confirmation ~> Confirmation
  end Shipped
```

Write the steps in story order: each flows into the next. Indent with spaces. `#` starts a comment.

## Steps

| Write | To get |
|---|---|
| `start`, `end` | Start and end events. `start timer`, `end error` and others give the typed ones |
| `task`, `user`, `service`, `script`, `manual`, `rule` | Tasks |
| `send`, `receive` | Send and receive tasks |
| `catch message Paid`, `throw signal Done` | Events on the way |
| `wait 3 days` | A timer |
| `sub Handle payment` and an indented block | A subprocess |
| `note Some text` | A note on the step above |

## Pools and lanes

`pool Name` holds an indented process. `lane Name` puts every step after it in that lane, until the next `lane`. `pool Bank [collapsed]` is a pool with nothing shown inside.

## Decisions and parallel work

A gateway is `xor` (one branch), `and` (all), `or` (some) or `event` (whichever happens first). Its branches are indented under it, and join again by themselves:

```bpmnt
start
xor Approved?
  yes: task Ship
  no:
    task Notify customer
    end Rejected
and
  - task Archive
  - task Invoice
end
```

## Jumps and messages

| Write | To get |
|---|---|
| `-> Check order` | A flow to a step by its name, such as a loop back |
| `-(after review)-> Check order` | The same, with a label |
| `~> Receive order` | A message to a step in another pool |
| `~(invoice)~> Bank` | A message with a label |
| `task Check @c1`, then `-> @c1` | An ID, for when two steps have the same name |

Data goes in brackets: `task Check stock [reads: Inventory, writes: Report]`. So does colour: `[color: #d6eadf]`.
