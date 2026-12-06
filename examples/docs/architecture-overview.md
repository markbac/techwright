# Overview

The [[c4:node|sensor node]] measures temperature and humidity and sends the readings to the [[c4:cloud]].
Its [[c4:driver]] reads the sensors on a timer, and the [[c4:buffer]] keeps readings while the network is down.

The [[c4:uplink]] publishes them: its [[c4:publisher]] builds the messages, and its [[c4:session]] keeps the TLS
session open. New firmware comes through the [[c4:updater]].

Each link above names an element of `architecture/workspace.dsl` by its identifier. In this document it leads to the
element's row in the catalogue; in techwright web, Ctrl+click opens the line that defines it. `techwright lint` warns
about an identifier the model does not have (`C4005`).
