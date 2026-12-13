---
title: "The reusable workflows"
type: reference
topic: spaces
status: Draft
owner: markbac
review_due: 2027-06-30
---

# The reusable workflows

## The inputs

Every workflow takes these inputs:

| Input | Default | What it is |
| --- | --- | --- |
| `techwright` | the latest 0.x from GitHub | What `pip` installs. Pin a version here, such as `techwright[web] @ git+https://github.com/markbac/techwright@v0.2.0` |
| `working-directory` | `.` | The folder of `techwright.yml` |
| `python-version` | `3.14` | The Python to install techwright with |

And these are each workflow's own:

| Workflow | Input | Default | What it is |
| --- | --- | --- | --- |
| `docs-check` | `space` | every space | A space of `techwright.yml` to check |
| `docs-check` | `sarif`, `comment` | true | Send lint issues to code scanning, and comment the section changes |
| `docs-check` | `build` | false | Also build the documents, as a workflow artifact |
| `docs-site` | `site-dir` | the site's own | Where `techwright site build` writes the site |
| `docs-site` | `pages-path` | none | Keep the site as an artifact for another Pages site to publish, see below |
| `docs-release` | `latest` | `auto` | Mark the Release as the repository's latest: `auto` does so except in a source repository |
| `docs-release` | `pages-branch` | none | A branch to publish each approved version's site to |
| `docs-review-due` | `folder`, `days` | `.`, 14 | The documents to look at, and how soon a review counts as due |

## The tool image

The workflows build diagrams and documents in techwright's tool container. Building it takes up to half an hour, so
techwright's own CI publishes it to the GitHub Container Registry, as `ghcr.io/markbac/techwright-tools`. It is
tagged by the hash of its definition. When techwright needs an image that is not on the machine, it pulls the one
with that hash. Only when the registry does not have it, or cannot be reached, is it built.

The same happens on a desktop. To use another registry, such as a mirror inside a company, set it in
`techwright.yml`:

```yaml
runtime:
  image: registry.example.com/tools   # or none, to always build the image here
```

The `TECHWRIGHT_IMAGE_REGISTRY` environment variable, when it is set, wins over the setting. `techwright tools pull`
fetches the image now, and `techwright tools push` copies it into a registry of your own.

## techwright's own releases

techwright itself is released with a tag `vMAJOR.MINOR.PATCH`, which must match `techwright.__version__`. The
release workflow builds the package and pushes the images under the version too. It then moves the major tag, such
as `v0`, to the release and makes the GitHub Release.
