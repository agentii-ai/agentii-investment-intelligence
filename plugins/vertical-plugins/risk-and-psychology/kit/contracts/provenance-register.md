# Provenance register — Office kernel (073)

Every external source consulted for the 073 XLSX/PPTX kernel, with its licence and what
was taken. MIT-core policy: only MIT/BSD/Apache-2.0 code may be copied into the kernel;
GPL/AGPL/EUPL/unlicensed sources may inform concepts but never contribute code or data.

| Source | Repository / origin | Commit / version | Licence | Files consulted | What was taken | Attribution | Restricted |
|---|---|---|---|---|---|---|---|
| openpyxl | github.com/openpyxl/openpyxl | 3.1.5 (PyPI) | MIT | `openpyxl.workbook`, `worksheet`, `chart`, `styles`, `formatting`, `utils` | Runtime dependency; XLSX write/read; named styles; native chart XML anchors | `openpyxl` MIT notice retained via dependency | No |
| python-pptx | github.com/scanny/python-pptx | 1.0.2 (PyPI) | MIT | `pptx.presentation`, `slide`, `shapes`, `chart`, `oxml`, `notes` | Runtime dependency; native PPTX build; theme/layout application | `python-pptx` MIT notice retained via dependency | No |
| lxml | github.com/lxml/lxml | 6.1.x (PyPI) | BSD-3-Clause | `lxml.etree` | OOXML theme/master/slide XML editing, comments part authoring | BSD notice retained via dependency | No |
| Pillow | github.com/python-pillow/Pillow | 13.0.0 (PyPI) | HPND (MIT-like) | `PIL.Image` | Render image size/contrast sampling | Notice retained via dependency | No |
| LibreOffice | documentfoundation.org | 26.8 headless | MPL-2.0 | `soffice --headless --convert-to` | External process for recalculation and PDF/PNG rendering; never linked | Declared as system dependency | No |
| Anthropic financial-services | github.com/anthropics/financial-services | inspected 2026-06 | MIT | `excel`, `powerpoint`, `dcf`, `comps`, `lbo` skills | Number-format taxonomy, blue/black/green legend, audit checklist, chart hygiene rules (reimplemented) | See `specs/073-financial-xlsx-pptx/refs/skills-evaluation-2026-06.md` | No |
| XlsxWriter | github.com/jmcnamara/XlsxWriter | inspected 2026-06 | BSD-2-Clause | docs, chart API | Chart XML flag patterns, `delete_axis`/overlay behaviour (reimplemented) | Noted in research.md | No |
| 072 kit | local `agentii-investment-intelligence/` | v3.3.0 | internal | `templates/design-tokens.json`, `scripts/report_types.py`, `contracts/deck-html.md` | Design tokens, deck anatomy, report-type registry patterns | Internal | No |
| Interview corpus | `specs/073-financial-xlsx-pptx/refs/*.srt` | 2025–2026 | commentary | 17 operator interviews | Invariants (as-of, provenance, audit trail, wiring, cost, checkpoints) rephrased as requirements; no text copied | See `refs/best-practices-transcripts-2026-11-23.md` | No |
| Sohn pitch corpus | owner's multimodal analysis of publicly presented Sohn Conference videos; source `/Volumes/Mac1T/Pitches/Sohn Conference Foundation`, analysis `/Users/frank/T/video-to-slides/output/Sohn Conference Foundation` | analysed 2026-12-04 | form and methodology only; third-party conference content not redistributed | 27 videos / 39 pitch units; `_corpus/playbook`, `prompt_library`, `rubric.md` | Twelve slide archetypes, normative sequence, duration budget, argument patterns and rubric dimensions (reimplemented as deck contracts and gates); no deck text, slide image, template or verbatim quote copied | See `specs/073-financial-xlsx-pptx/refs/sohn-pitch-corpus-2026-12-04.md` | Yes — no content copied |

Rules:

- A source marked **Restricted** never enters kernel imports; a test-only dependency is
  declared here and in `requirements-dev.txt` with the restriction recorded.
- Copied code must carry its upstream licence header and an entry in `NOTICE` if the
  licence requires it.
- A new dependency is added only after this table is updated in the same change.
