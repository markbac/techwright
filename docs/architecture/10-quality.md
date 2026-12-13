---
title: "10 Quality requirements"
control: none
---

# 10 Quality requirements

The [quality requirements](../requirements/02_quality.md) say how well techwright must work, each with a measure.
The goals of chapter 1 are the most important of them:

| Goal | Met by |
|---|---|
| The same result everywhere | Every tool in one image, pinned and checked; the same commands in CI ([AD-02](decisions/0002-every-tool-runs-in-one-container-image.md)) |
| Nothing lost quietly | A failure stops with the tool's own message, and lint reports every problem in one list |
| The user's files are safe | A build writes only its own files, and every edit on the server is a Git commit |
| A record of approval | Each approved version is a tag with its approver, and frozen files have checksums ([AD-22](decisions/0022-a-release-is-a-git-tag-and-everything.md)) |
