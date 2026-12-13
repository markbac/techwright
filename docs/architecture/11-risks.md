---
title: "11 Risks and technical debt"
control: none
---

# 11 Risks and technical debt

What could go wrong, and what is known to be unfinished.

| Risk or debt | Effect | What limits it |
|---|---|---|
| A controlled document made of several pages | Approve compares the document's own page. A change only to an included chapter is not seen as a change, and the version is not suggested from it | Change the controlled page's front matter or text in the same change. A later version should compare the included pages too |
| GitHub's APIs for pull requests, comments and releases | Tested with stand-ins, not against GitHub itself | The fallback is the review file and a release committed to the repository |
| The reusable workflows on Gitea and Forgejo | Not run there | The guide says so; the workflows skip what is GitHub's own |
| The tool image is large, about 5 GB | A first build takes up to half an hour | CI publishes it to the GitHub Container Registry, and techwright pulls it by hash |
| One server process | Up to about 20 people at once | Live documents are in memory and saved as Yjs updates; the files stay the store |
| Vale's own versions differ | A sentence rule can count differently from one version to the next | CI pins Vale, and authors use the same version |
