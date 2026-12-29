# Contract — Report/deck CLI and skill entry (072)

**Status**: normative · **Spec**: FR-050–FR-058, FR-070–FR-087, FR-090–FR-095

## 1. Names

| Name | Status | Resolves to |
|---|---|---|
| `agentii.report` | primary skill/command | the report pipeline |
| `agentii.deck` | thin alias | `agentii.report --format deck` |
| `agentii.synthesize` | deprecated alias, one release | `agentii.report` |

There is **one implementation, one registry entry and one template set**. `agentii.deck` and `agentii.synthesize` are aliases, not second skills.

## 2. Steps — LLM judgment vs deterministic execution

The pipeline separates narrative judgment from deterministic execution. The **skill** owns the narrative steps; the **Python CLI** (`scripts/report_cli.py`) owns the deterministic steps. A Python subcommand never authors prose.

| Step | Owner | Invocation | Input → output |
|---|---|---|---|
| `outline` | skill (LLM) | `/agentii.report` step | pack → `report/outline.md` or `deck/slide-plan.yaml` |
| `body` | skill (LLM) | `/agentii.report` step | outline + pack → `report/body.html` or `deck/body.html` |
| `front-matter` | skill (LLM) | `/agentii.report` step | final body → `report/front-matter.json` or `deck/front-matter.json` |
| `pack` | CLI | `python3 scripts/report_cli.py pack --thesis <dir>` | thesis artifacts → `report-input.md` + `metrics.json` + `sources.json` |
| `validate` | CLI | `python3 scripts/report_cli.py validate --thesis <dir> --artifact report\|deck` | authored artifacts → gate findings |
| `assemble` | CLI | `python3 scripts/report_cli.py assemble --thesis <dir> [--check-only]` | body + front matter + type → deliverable HTML |
| `render` | CLI | `python3 scripts/report_cli.py render --thesis <dir> [--keep-pdf] [--verify]` | HTML → PDF + PNGs + manifest |
| `measure` | CLI | `python3 scripts/report_cli.py measure --thesis <dir> --artifact report\|deck` | rendered HTML → measurement JSON |

Each step is independently invocable and fails loudly with the missing input path and the remedy. The skill calls the CLI; the CLI never calls the skill.

## 3. Format selection

```bash
agentii.report ... --format report|deck|both   # default: report
agentii.deck   ...                              # equivalent to --format deck
```

| Invocation | Output |
|---|---|
| `agentii.report` (no format) | portrait report only |
| `agentii.report --format deck` | landscape deck only |
| `agentii.deck` | landscape deck only; identical to the previous line |
| `agentii.report --format both` | both, each gated independently |

**Precedence.** `report/report.json` declares the report type and the default format. An explicit `--format` overrides the format for that run; the resolved value is recorded in the manifest. The **type** is never overridden by a flag — changing it is a declaration change, and a type change after the body is final invalidates the skeleton.

**Natural-language rule.** A request that mentions slides/deck/presentation **without** an explicit format MUST be confirmed before generation: e.g. "You asked for a report but mentioned slides. Generate the landscape deck, the portrait report, or both?" Silent intent inference is forbidden.

**Partial failure.** Under `both`, a passing output is delivered and a blocked output is reported by name with its reason and missing surface. The run MUST NOT silently drop an output, and a blocked deck MUST NOT fail the portrait report.

## 4. Artifact paths

```text
theses/{nnn}-{slug}/
├── report/
│   ├── report.json            # type/format declaration (required before authoring)
│   ├── outline.md             # report outline (Q94)
│   ├── body.html              # authored portrait body
│   ├── front-matter.json      # authored last; body_hash pinned
│   ├── metrics.json           # pack output
│   ├── sources.json           # pack output — used surfaces + verbatim view-page URLs (view-page-citations.md)
│   ├── readability.json       # 058 scored tier (author)
│   ├── manifest.json          # this contract
│   └── pages/                 # render PNGs + manifest (scratch)
├── deck/
│   ├── slide-plan.yaml        # authored first
│   ├── body.html              # authored slides
│   ├── front-matter.json      # cover subtitle + executive summary + section conclusions; body_hash pinned
│   ├── speaker-notes.md       # narration, one entry per slide
│   ├── manifest.json          # deck manifest
│   └── pages/                 # render PNGs + manifest (scratch)
├── thesis-report.html         # deliverable (portrait)
├── thesis-report.pdf          # deliverable (portrait)
├── deck-report.html           # deliverable (landscape)
└── deck-report.pdf            # deliverable (landscape)
```

## 5. Exit codes

| Code | Meaning |
|---:|---|
| 0 | clean; all requested outputs delivered |
| 1 | missing input (thesis, pack, outline, slide plan, body, front matter) |
| 2 | gate failure (type/chapter/cover/exhibit/deck/front matter) |
| 3 | render dependency missing (Chrome or poppler) |
| 4 | stale pin (body changed after front matter; registry/template/design-token drift) |
| 5 | partial success under `both` (one output delivered, one blocked and named) |

A non-zero exit MUST name the failing artifact and the remedy; a silent skip is never valid.

## 6. Manifest

Every delivered output writes the manifest defined by `contracts/report-manifest.schema.json` (one manifest per output; a `--format both` run writes both). The manifest records the report type and registry version, template and design-token versions, sources/body/front-matter/slide-plan hashes, format, as-of, generated_at, logo source, exhibit count, readability score, overflow-check method, `view_page_citations{count,classes[],family_table_version}`, status and a blocked reason when applicable.

## 7. Staleness

`converge` compares the manifest pins with the disk:

- a body edit after front matter → `stale-front-matter` (exit 4);
- a registry/type change → `stale-report-skeleton`;
- a template or design-token change → `stale-template`;
- a sources-hash change → `stale-sources`.

The remedy is to re-run the affected mode, never to hand-edit the assembled HTML.

## 8. Render contract

- Portrait: US Letter `215.9 × 279.4 mm`; PDF page count equals `data-report-page` count; zero overflow.
- Deck: `720 × 405 pt`; PDF page count equals `data-slide` count; zero overflow.
- The delivered PDF MUST be produced by the kit's renderer (Chrome headless), not an external print dialog. An A4 or Safari-produced PDF is a delivery failure.
- `--keep-pdf` is required for delivery; the PDF lands beside the HTML, not in the scratch `pages/` directory.

## 9. Compatibility

The deprecated `synthesize` alias accepts the historical `pack|assemble|render` calls for one release. Its `author` mode maps to `body` + `front-matter`; a caller that still writes a single `content.html` is served by a compatibility shim that treats it as `body.html` and refuses to assemble without a front-matter record (the shim never invents a summary).
