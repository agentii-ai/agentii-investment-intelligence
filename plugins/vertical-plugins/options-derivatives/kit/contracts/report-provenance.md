# Contract — Provenance and standards (072)

**Status**: normative · **Spec**: FR-060–FR-063

## 1. Two sources, two different things

| Source | What it governs | What it does **not** govern |
|---|---|---|
| Morgan Stanley corpus (`/Users/frank/JMM/industry/`, 73 recurring reports in 4 families) | **Form**: report families, stable chapter shapes, cover anatomy, exhibit patterns, page density, 16:9 deck layout and navigation | Argument quality, wording, content, ratings, forecasts |
| McKinsey strategy-presentation standard | **Deck argument**: one page = one model/question/viewpoint, pyramid principle, MECE, action titles, at-a-glance comprehension | The concrete 16:9 layout and production patterns |

Where the two differ on a deck, the **McKinsey bar governs** the argument; the measured Morgan Stanley Physical AI volumes are the layout/production reference, not the ceiling.

## 2. What may not be ingested

- No Morgan Stanley report text, exhibit data, tables, chart values, ratings, price targets or analyst commentary may be copied, quoted, paraphrased into content, or stored in a registry, template, test fixture or artifact.
- The corpus is measured for **structure and counts only** (page counts, section presence, exhibit counts, column widths, badge types). The measurements are recorded in `spec.md` and `research.md`.
- Spec 039's ruling applies by extension: *"Paraphrase methodology only… Skills MUST NOT reproduce transcript text or verbatim course phrasing."*

## 3. Source tags on requirements and registry entries

Every report-type declaration and every gate records one of:

- `source: corpus-derived` — the shape was measured from the corpus (e.g., the 11 tracker categories, the two-column cover ratio, the 16:9 deck geometry).
- `source: owner-standard` — the requirement is the owner's own standard and is **not** claimed as corpus-derived (e.g., the chapter-heading-as-conclusion rule, the golden-ratio cover requirement, the McKinsey deck argument bar).

A type whose fields mix sources keeps the predominant `source` and records the split in **`provenance_notes`** (e.g., "skeleton and exhibit floor corpus-derived; claim-heading rule and golden-ratio cover owner-standard"). A gate's provenance is recorded in its implementation comment and its negative-fixture name; a gate whose provenance is unclear is marked `owner-standard` until evidence is recorded.

## 4. Logos and trademarks

- Logo assets are operator-provided, stored at `assets/logos/{TICKER}.{svg,png}` or the thesis-local `report/assets/`.
- The kit never fetches a logo over the network.
- A missing or uncertain asset falls back to a typographic wordmark; a placeholder rectangle or broken image is a failure.
- The operator is responsible for the right to use a logo in a distributed report.

## 5. Compliance boundary

- Report type badges (`THESIS`, `TRACKER`, `TAKEAWAYS`, `MARKET SHARE`) are internal format labels, not broker-dealer ratings.
- 072 introduces no analyst certification, rating, price target or regulated research disclosure.
- The existing template-owned disclaimer (`templates/disclaimer.md`, spec 046 Q139) is the legal tail for reports and the final slide for decks; the deck cover carries a one-line notice pointing to it.
- The report and deck are research/analysis documents, not investment advice; the disclaimer says so.

## 6. Evidence of compliance

| Check | Evidence |
|---|---|
| No external resource dependency | `report-html.md` §2/§6, `deck-html.md` §7; offline render test |
| No MS content | a repository scan for quoted MS strings; the corpus-derived fields carry only counts/shapes |
| Source tags present | every registry entry has `source`; gate comments/tests name the provenance |
| Disclaimer present | report final page; deck final slide; cover notice |
| No rating/PT | a schema/scan check; no such field exists in the manifest or type |
| Logo provenance | manifest `logo_source`; no URL accepted |
