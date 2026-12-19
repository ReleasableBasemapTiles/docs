---
paths:
  - "scripts/assemble.py"
  - "sources.toml"
  - "zensical.toml"
  - "tests/test_assemble.py"
---

# The build and the navigation

Background: [How the build works](../../CONTEXT.md#how-the-build-works) in CONTEXT.md. Read it before changing the navigation or a per-page rewrite.

- Every page in every source's nav must be placed by some tab. A new top-level section upstream stops the build and names its pages: add a selector to a `[[tabs]]` entry (or a group in one) in `sources.toml`. A selector that matches nothing (renamed or removed upstream) also stops the build: fix the selector.
- A page's address is its path in its source. A tab or group adds nothing to it, so rearranging tabs changes no address. When a source moves or renames a page, fix it there, and add the old path to `[project.plugins.redirects.redirect_maps]` in `zensical.toml` in the same change that updates anything here that links to it.
- Keep the redirects that are there, including the 43 from the old BTIS chapter pages (`btis/volume-N/section-<n>.md`) to their anchors.
- Every page in a tab keeps the navigation on the left. Do not hide it on a source's page; `show_navigation` takes it out if a source does.
- A new rewrite of a page's Markdown goes in `build`'s per-page loop and through `_outside_code`, which skips fenced code blocks.
- A problem the person running the build can fix is raised as `AssembleError`, with a message that says what to do. Do not let exceptions escape for it.
- A fourth source needs a kind function in `KINDS`.
- When the feature guide is merged into RBT-Public's `main`, change `ref` under `[sources.feature-guide]` in `sources.toml` to `"main"`.
- `site_url` in `zensical.toml` matches the custom domain.
