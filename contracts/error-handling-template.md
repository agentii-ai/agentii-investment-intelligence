<!-- error-handling-template.md — inserted by quality-scan.py --fix when a skill lacks ## Error Handling (spec 039 FR-016). -->
## Error Handling

- **MCP probe `UNREACHABLE`** (FR-E08(d)): stop and report. Wait once, then stop — never loop; never substitute WebSearch/WebFetch or model memory for agentii data, and never start the analysis.
- **No data / empty result**: state "no data found for {ticker} in the requested window" and stop; never fabricate values.
- **Coverage gap**: only when MCP is up and a required source is missing — annotate `coverage_gap` and proceed with partial analysis, naming what is missing.
- **Rate limit / source error**: report the degraded source and the fallback used; surface the AGENT_CONTRACT `error` reason.
- **Ambiguous ticker**: ask for disambiguation rather than guessing.
- **Web search**: allowed only when the user explicitly requests it — flagged `web_search_used: true`; never satisfies an agentii data or citation gate (FR-E08(d)).
