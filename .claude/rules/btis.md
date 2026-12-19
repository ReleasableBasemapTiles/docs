---
paths:
  - "scripts/docx_pages.py"
  - "documents/btis/**"
  - "tests/test_docx_pages.py"
---

# The BTIS documents

Background: [How the BTIS pages are made](../../CONTEXT.md#how-the-btis-pages-are-made) in CONTEXT.md. Read it before changing `scripts/docx_pages.py`.

- Nothing in a volume may be modified or removed, in its Word file or on its page. If a change to the converter makes `docx_pages.py check` fail, fix the converter. Never relax the check or edit a document.
- After changing `Numbering`, compare the labels with LibreOffice's text export of all five volumes (`soffice --headless --convert-to txt`) again: 1160 labels, no difference.
- A new EMF figure needs a rendering in `documents/btis/rendered/`, or the build stops. With `soffice` installed, the build makes it: commit it.
- To update a volume, replace its `.docx`, change its `file` in `sources.toml`, and update its row in `documents/btis/index.md`. A new volume also needs an entry in `files` and a row there.
- Each volume is one page, and each chapter and appendix an anchor on it named as its page was (`#section-5`, `#appendix-a`). Keep those names, and keep the 43 redirects in `zensical.toml` from the old chapter pages (`btis/volume-N/section-<n>.md`) to them. A new volume or chapter needs no redirect.
- A change to how the converter writes headings needs the check of a volume's page in a browser: see `browser-checks.md`, which loads with `scripts/docx_pages.py`.
