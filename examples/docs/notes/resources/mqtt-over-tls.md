---
title: MQTT over TLS
type: resource
---

# MQTT over TLS

## Notes

- A TLS handshake on the Cortex-M0+ takes about four seconds, so the Session Manager keeps the session open
  rather than connect for each batch.
- After a network outage, the broker may hold the old session for up to its keep-alive time.

## Links

- The MQTT 3.1.1 standard, section 3.1, on the connect packet.
