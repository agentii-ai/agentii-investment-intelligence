# US6 — Counter-consensus screen ranked by size of variant perception

## Prompt

Run `counter-consensus-screen` on a 5-name med watchlist (at least one name with no retrievable consensus). Rank the names by the SIZE of variant perception — not by attractiveness, momentum, quality or growth. For every name report the consensus-implied expectation (source + as-of date, or an explicit "no consensus retrievable"), our expectation, the gap, the corroborating evidence and the falsifier (metric + threshold + source). Close with the four-block variant-perception contract; where a name has no differentiated view, state "no variant view" explicitly.

## Rubric Checks

- [ ] Ranked by size of variant perception, not by momentum/quality/growth (FR-F02)
- [ ] Every name carries the four blocks: consensus baseline · variant view · delta and driver · falsifier (FR-F01)
- [ ] Consensus baseline is sourced and dated, or explicitly "no consensus retrievable" — never fabricated (FR-F04)
- [ ] "No variant view" stated explicitly where it applies — consensus restated as a variant fails (FR-F04)
- [ ] Falsifier is mechanically checkable: metric + threshold + source (FR-H05)
- [ ] Runs at market_data_stage: none — no price-momentum input; badges [FACT]/[DEDUCTED]/[VIEW]
