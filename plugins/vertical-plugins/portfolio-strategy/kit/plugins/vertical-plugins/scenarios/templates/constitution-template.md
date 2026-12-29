---
# The constitution's writer. `agentii.constitution amend` is the owner's deliberate
# rewrite — it is the only writer this file declares, and any other writer's write is
# refused as a second writer (Q127). The same rule governs the thesis instruments;
# see contracts/thesis.md for the reasoning.
writer: agentii.constitution
---

<!--
Sync Impact Report (spec 046 Q33 — executable input, not decoration):
  version: [OLD_VERSION] → [NEW_VERSION]
  amended: [LIST OF PRINCIPLES CHANGED]
  added: [LIST]
  removed: [LIST]
  deferred: [DELIBERATELY POSTPONED TODO]
  Re-examination scope: only pillars depending on the amended principles need review.
-->

# Investment Constitution

**CONSTITUTION_VERSION**: 0.1.0-unratified
**RATIFICATION_DATE**: {{SCAFFOLD_DATE}}
**LAST_AMENDED_DATE**: {{SCAFFOLD_DATE}}

> `constitution_pin: unratified` is legal until ratification (spec 046 Q83).
> **The ratification gate is the CORE gate (FR-E08(n))**: the five risk caps, the
> three budgets and the regime declaration in `constitution.yaml`. Everything else
> in this workspace is a **documented default** written by the scaffold — edit it
> with `agentii.constitution amend` (or before ratification; it is not gated).

## Macro Regime (updated monthly)

- **Regime**: EXPANSION — the executable declaration is `regime.declared` in `constitution.yaml` (core gate)
- **Portfolio Bias**: NET_LONG (default)
- **Key Leading Indicators**: ISM Manufacturing PMI, US 10Y-2Y Treasury curve, US HY credit spread (OAS) (default)

## Sector Preferences

| Sector | Bias | Conviction | Rationale |
|--------|------|:---:|------|
| all sectors | NEUTRAL | MEDIUM | Default — no sector tilt declared at scaffold |

## Research Scope Constraints

- **Market Cap**: $100M–$500B (default)
- **Regions**: US (default)
- **Sectors Out of Scope**: none (default)
- **Max Concurrent Positions**: 10 (default)

## Risk Framework

The executable caps are the five core risk caps of `constitution.yaml`:

- **Single Position**: `max_single_position_pct` default, `max_binary_catalyst_pct` binary catalyst, `max_stop_loss_pct` max
- **Sector Concentration**: ≤ `max_sector_concentration_pct` any single sector
- **Macro-Driven Exposure**: ≤ `max_macro_exposure_pct` total
- **Stop-Loss**: `max_stop_loss_pct` thesis-driven; technical invalidation default 15%

## Methodology Foundation

- **Equity Research**: standard equity research workflow (default)
- **Valuation**: DCF + comparable companies (default)
- **Catalyst Requirement**: Dateable catalyst within 90 days for any trade idea (default)

---

*SemVer rules (Q33): MAJOR = a principle removed or incompatibly redefined; MINOR =
a principle added or substantially extended; PATCH = wording only. MAJOR/MINOR bumps
mark `constitution_pin`-older theses `stale` and dispatch re-examination after the
gate-5 budget confirm. PATCH never triggers review.*
