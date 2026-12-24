---
title: C4 model (Structurizr)
suffix: .dsl
summary: One model of a system, and the C4 views drawn from it
---
```structurizr
workspace "Shop" "How the shop is built" {
    model {
        customer = person "Customer"
        shop = softwareSystem "Shop" {
            web = container "Web app" "Where customers buy" "Python"
            db = container "Orders" "Every order" "PostgreSQL" {
                tags "Database"
            }
        }
        payments = softwareSystem "Payments" "Takes the money"

        customer -> web "Buys with"
        web -> db "Reads and writes"
        web -> payments "Charges cards with" "HTTPS"
    }
    views {
        systemContext shop "Context" {
            include *
            autolayout lr
        }
        container shop "Containers" {
            include *
            autolayout lr
        }
        styles {
            element "Database" {
                shape cylinder
            }
        }
    }
}
```

The `model` says what there is, and `views` which pictures to draw of it. Choose the view above the drawing. `//` and `#` start a comment.

The drawing is of the saved file, so it follows a moment after you stop typing.

## Model

| Write | To get |
|---|---|
| `name = person "Label" "Description"` | A person |
| `name = softwareSystem "Label" "Description" { }` | A system, with its containers inside |
| `name = container "Label" "Description" "Technology" { }` | A container, with its components inside |
| `name = component "Label" "Description" "Technology"` | A component |
| `a -> b "Description" "Technology"` | A relationship |
| `tags "Database"` | A tag, to style it by |

## Views

`systemLandscape`, `systemContext system`, `container system`, `component container` and `deployment system environment`. Each takes a key in quotes, then a block with `include *` and `autolayout`, which is `lr` or `tb`.

Under `styles`, `element "Tag" { }` takes `shape`, `background` and `color`, and `relationship "Tag" { }` takes `style` and `color`.
