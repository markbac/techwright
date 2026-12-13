---
title: "2 Constraints"
control: none
---

# 2 Constraints

What the design had to keep to. The [constraints](../requirements/03_constraints.md) of the requirements list each
one with its reason. In short:

- **Platforms**: Linux and Windows 11, with Docker Engine; on Windows it runs inside WSL 2.
- **Python**: the package installs with pip and runs on Python 3.10 or later, with no Node.js needed to install it.
- **Licences**: every tool in the image is free to use and redistribute.
- **Reach**: the server runs on a home network or a VPN, so GitHub cannot call it.
