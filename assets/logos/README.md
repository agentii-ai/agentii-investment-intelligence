# Report logo assets

Operator-provided brand marks for the report/deck cover (spec 072 FR-014/FR-015).

- File name: `{TICKER}.svg` or `{TICKER}.png` (uppercase ticker, e.g. `NVDA.svg`).
- Preferred format: SVG (vector, prints sharply). PNG is accepted.
- Resolution order: thesis-local `report/assets/logo.{svg,png}` → this directory →
  typographic wordmark.
- The kit never fetches a logo from the network. A missing asset is a normal
  state, not an error.
- The assembled file embeds the chosen asset as a base64 data URI, preserving
  aspect ratio and fitting within 40 × 20 mm.
- Size cap: 512 KB per asset. A larger file is skipped (the wordmark is used)
  so a stray high-resolution PNG cannot bloat every deliverable.
- The operator is responsible for the right to use a logo in a distributed
  report. If rights are uncertain, use the wordmark fallback.
- The report manifest records the resolved `logo_source` (asset path or
  `wordmark`).
