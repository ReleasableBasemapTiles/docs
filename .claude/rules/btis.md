---
paths:
  - "scripts/docx_pages.py"
  - "scripts/clear_white.py"
  - "documents/btis/**"
  - "tests/test_docx_pages.py"
  - "tests/test_clear_white.py"
---

# The BTIS documents

Background: [How the BTIS pages are made](../../CONTEXT.md#how-the-btis-pages-are-made) in CONTEXT.md. Read it before changing `scripts/docx_pages.py`.

- Nothing in a volume may be modified or removed, in its Word file or on its page. If a change to the converter makes `docx_pages.py check` fail, fix the converter. Never relax the check or edit a document.
- After changing `Numbering`, compare the labels with LibreOffice's text export of all five volumes (`soffice --headless --convert-to txt`) again: 1160 labels, no difference.
- A new EMF figure needs a rendering in `documents/btis/rendered/`, or the build stops. With `soffice` installed, the build makes it: commit it.
- A cover's banner and seal are shown as PNG renderings with the white round them transparent. The build does not make one and does not stop without one: a banner or seal whose file has changed shows on white again. After replacing a volume, run `python scripts/clear_white.py` (it needs Pillow, which is not in `requirements.txt`), commit what it writes, and look at the cover in both schemes. Make no other picture transparent: the rest are drawn on white, as printed.
- To update a volume, replace its `.docx`, change its `file` in `sources.toml`, and update its row in `documents/btis/index.md`. A new volume also needs an entry in `files` and a row there.
- Each volume is one page, and each chapter and appendix an anchor on it named as its page was (`#section-5`, `#appendix-a`). Keep those names, and keep the 43 redirects in `zensical.toml` from the old chapter pages (`btis/volume-N/section-<n>.md`) to them. A new volume or chapter needs no redirect.
- A change to how the converter writes headings needs the check of a volume's page in a browser: see `browser-checks.md`, which loads with `scripts/docx_pages.py`.
