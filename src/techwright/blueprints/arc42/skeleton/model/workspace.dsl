workspace "{{name}}" "The C4 model of {{name}}, for arc42 chapters 3, 5 and 7." {
    model {
        user = person "User" "Uses the system."
        system = softwareSystem "{{name}}" "What the system does." {
            app = container "Application" "Does the work." "Python"
            store = container "Store" "Keeps the data." "PostgreSQL" "Database"
        }
        user -> app "Uses"
        app -> store "Reads and writes"

        deploymentEnvironment "Live" {
            deploymentNode "Server" "" "Linux" {
                containerInstance app
                containerInstance store
            }
        }
    }
    views {
        systemContext system "Context" {
            include *
            autoLayout lr
        }
        container system "Containers" {
            include *
            autoLayout lr
        }
        deployment system "Live" "Deployment" {
            include *
            autoLayout lr
        }
        styles {
            element "Database" {
                shape cylinder
            }
        }
    }
}
