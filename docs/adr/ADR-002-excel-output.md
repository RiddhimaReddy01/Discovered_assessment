# ADR-002 — Output: Excel Workbooks

**Status:** Accepted  
**Date:** 2026-12-10

---

## Context

Output must be "ready to send" to hiring managers. We considered three options: HTML report, email draft (`.eml`), and Excel workbook.

## Decision

Excel workbooks (`.xlsx`) via `openpyxl`.

## Reasons

- The office manager already works in Excel — no learning curve and no install.
- Each workbook can be attached directly to an email without conversion.
- Excel supports sorting, filtering, and colour-coding out of the box, so a manager can work the list interactively.
- HTML requires a browser and breaks when forwarded as email.
- `.eml` drafts tie the tool to a specific mail client and require SMTP or Outlook COM automation.

## Rejected Alternatives

- **HTML:** good for display, bad for forwarding and editing.
- **Email draft:** highest friction to build; couples the tool to mail infrastructure.

## Consequences

Requires `openpyxl` (small, pure-Python, well-maintained). No live hyperlinks in the output; a v2 improvement could add a `mailto:` link per candidate.
