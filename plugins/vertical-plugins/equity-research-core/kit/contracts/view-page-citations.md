# Contract — View-page citations (072)

**Status**: normative · **Spec**: FR-090–FR-095 · **URL shape owned by reference**: spec 041 (FR-055 / FR-063; `specs/041-data-pipelines-fmp/contracts/citation-url.md`, `contracts/medical-viewer.md`)

Every citation hyperlink in a report or a deck is a full platform view-page URL across every registered view-page class — not only `sec`/`ect` filings.

## 1. URL form — owned by spec 041

```
https://agentii.ai/v/{owner}/{citation_id}/{page?}
```

- `owner` is the polymorphic subject key: a bare ticker, `CHEMBL…`, `NDA…`/`BLA…`/`ANDA…`, a device submission, `ing:UNII-…`, `universe`, an AdCom meeting slug, or a reserved word.
- `citation_id` is the class-prefixed id (`sec83`, `ect83`, `fda245`, `ref28`, `med1`, `drugs1`, `devices1`, …).
- `page` is optional and canonical as `page{N}`.
- The URL is **copied verbatim from the pack**. It is never reconstructed from a ticker and citation id; the legacy short form (`/view?t={TICKER}&c={citation_id}&p={N}` — accepted by spec 041 §1.1 as a backup for general links, forbidden in a report or deck) is rejected; an external URL (e.g. clinicaltrials.gov, Drugs@FDA) is not a view-page citation and never substitutes for one.

## 2. Admissible classes — registry-driven

The admissible classes are the platform citation contract's owner-family registry and citation categories. **072 maintains no allow-list.** The kit ships `contracts/citation-families.json` — a versioned, generated **offline copy** of the family table (drift-tested against spec 041; the manifest records its version).

Recognised at v1: document citations (`sec`/`ect`, `fda`/`ref`), drug-knowledge cards (`CHEMBL…/med1/pageN`), universe snapshots (`universe/drugsN|devicesN/pageN`), plus any class the table later declares (e.g. a clinical-trial view page once registered — 072 defines no URL shape of its own). An owner family or citation class the table does not resolve **fails**; it is never silently accepted and never rewritten to a ticker.

**Refresh rule**: when the platform registry changes (spec 041 `citation-url.md` / `medical-viewer.md`), regenerate `contracts/citation-families.json` from those contracts, bump its `version`, and run the drift test; the report/deck manifests record the version in `view_page_citations.family_table_version`, and `converge.py` marks a report stale when the version changes. No allow-list is ever edited in 072 itself.

## 3. Pack inputs — `report/sources.json`

| Field | Rule |
|---|---|
| `used_surfaces[]` | the evidence data surfaces the report used, derived by `pack` from the retrieval artifacts / metrics sources; each carries `view_page_class` (`null` when the surface has no view page) |
| `view_pages[]` | every view-page URL present in the pack: verbatim `url`, `owner`, `owner_family`, `citation_id`, `class`, `label`, `source_surface` |
| `citation_family_version` | the offline family-table version used to resolve classes |

A surface not in `used_surfaces[]` creates no coverage requirement.

## 4. Gates

| Gate | Rule | Blocking? |
|---|---|---|
| `citation-antifabrication` | every `agentii.ai/v/…` href in `body.html` is an exact member of the pack's `view_pages[]` **and** resolves against the family table (owner family + citation-id class). Unregistered family, malformed class, unbacked URL, ticker-rewritten link, legacy `/view?t=…` short form → fail. | yes |
| `citation-coverage` | for each `used_surfaces[]` entry with a non-null `view_page_class`, ≥1 pack-backed body link of that class; report-level per class (not per claim, not per chapter); failure names the class and the surface | yes |
| `view-pages` | the assembler-owned **View pages / Sources** appendix exists, is generated from body links only (no URL absent from the body, no hand-authored URL), grouped by class; sits immediately before the disclaimer; not a chapter, not in contents (exempt FR-030/FR-038); when the body cites no view-page link there is no appendix and the gate passes trivially | yes |
| `deck-citations` | every exhibit slide's source line carries a view-page link for its data surface; the sources appendix slide is an assembler-owned slide immediately before the disclaimer slide (FR-086), not a content section; the same anti-fabrication and coverage gates apply | yes |

## 5. Inline placement

- A pillar's evidence ref accepts a view-page citation as a first-class form (FR-033).
- Every exhibit source line and the table citation column carries the view-page link for its data surface (FR-041, FR-046, FR-092(a)).
- The visible label comes from the pack's citation label (e.g. `10-Q p28`, `drug card CHEMBL998 p1`, `universe drugs1 p1`) — never a fabricated ticker.

## 6. Appendix

- **Report**: an assembler-owned **View pages / Sources** tail page generated mechanically from the body's distinct view-page URLs — grouped by class, each entry carrying its label and full URL, deterministic order. It is not a chapter, is not in the contents, is exempt from FR-030/FR-038, and sits immediately **before** the template-owned disclaimer so the disclaimer stays the final page (FR-045). It is excluded from the body-page fill band.
- **Deck**: an assembler-owned sources appendix slide immediately before the disclaimer slide (FR-086), not a content section.
- A link absent from the body never appears in the appendix; nothing is hand-authored.
- A body that cites no view-page link gets **no appendix** (the appendix exists exactly when the body cites a view-page link); the `view-pages` gate passes trivially in that case.

## 7. Manifest

`view_page_citations: {count, classes[], family_table_version}` — added to `report-manifest.schema.json`.

## 8. Negative fixtures (FR-053)

- an unregistered owner family (e.g. `12345/med1/page1` — a key matching no family pattern; note `FOO` would match the ticker family `^[A-Z]{1,5}$`) → fail;
- an unbacked non-ticker URL (`CHEMBL1234/med1/page1` absent from the pack) → fail;
- a structured-owner URL rewritten to a ticker → fail;
- the legacy `/view?t=…` short form → fail;
- a used surface with zero class links → the coverage gate fails naming the class and the surface;
- an appendix link absent from the body or hand-authored → the `view-pages` gate fails.

## 9. What MUST NOT change

- the spec 041 URL shape, owner-key dispatch order and citation-id immutability;
- the disclaimer as the report's final page and the deck's final slide.
