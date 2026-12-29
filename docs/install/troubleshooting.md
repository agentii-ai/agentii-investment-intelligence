# Installation Troubleshooting

Install problems that are NOT skill bugs — network, host platform, and workspace
bootstrap. See also [global-mcp-setup.md](./global-mcp-setup.md).

## MCP unreachable (network case)

**Symptom**: `claude mcp list` shows `agentii` timing out after 30000ms, or a skill
waits on `listMcpResources(agentii)` and never becomes ready.

**Cause (measured)**: direct egress to `mcp.agentii.ai` may fail, and the **Claude
Code MCP client does not honor `HTTP_PROXY` / `HTTPS_PROXY`** (even with
`NODE_USE_ENV_PROXY=1`). Setting a proxy env var therefore does not make the MCP
client reach the server.

**Fix — pick one**:

1. **TUN / global-routing mode** on your proxy client. Verify:
   `curl -s -o /dev/null -w '%{http_code}' https://mcp.agentii.ai/mcp/health` → 200,
   then `claude mcp list` shows `agentii` connected.
2. **Local forwarder**: a localhost HTTP forwarder that reaches
   `https://mcp.agentii.ai/mcp` through your upstream proxy; point `.mcp.json` at the
   localhost URL. No proxy helper ships in this package (documentation only).

**Skill health-probe note**: the skill-side `curl` health probe DOES read the
environment — export `HTTPS_PROXY` (or `HTTP_PROXY`) for it separately.

**Wait-once-then-stop (FR-E08(d))**: when the MCP probe reports `UNREACHABLE`, the
skill stops and reports. It waits once, then stops — it never loops, and never
substitutes WebSearch/WebFetch or model memory for agentii data.

## Existing install from before 2026-12-29 (pre-fix local copy)

**Symptom**: after pulling the 2026-12-29 package fixes, `/agentii:<name>` for a
newer skill (e.g. `/agentii:company-lifecycle-report`) reports "Unknown command",
and the skill bodies are still the pre-fix text (no `MCP probe UNREACHABLE → stop
and report` line).

**Cause**: the workspace's `.claude/` still carries the pre-fix local copy — 53
legacy command wrappers and the pre-flatten skill bodies. The files on disk are
older; nothing was un-installed.

**Fix**: re-run the installer from the checkout once (restart Claude Code after):

```bash
bash scripts/copy-skills-local.sh <workspace>   # --dry-run previews without writing
```

It writes the 85 flat skills, replaces the legacy wrapper set with the 86-file
set (85 registry wrappers + the `deck` alias), re-extracts
`<workspace>/.claude/agentii-kit/`, and prunes only names a previous run of this
same installer recorded. A new session re-reads the `/agentii:*` command list.

**Do not** run an older refresh script whose globs still point at
`plugins/vertical-plugins/*/skills/agentii/*` or
`plugins/vertical-plugins/*/commands/*`: those paths were removed by
FR-E08(a)/(b), so the script finds no sources and its manifest prune deletes the
installed skills and wrappers.

## Workspace git bootstrap (U13)

A workspace should be a git repository on `main`:

```bash
git init -b main
printf 'market-data/\nraw-data/\n.DS_Store\n.claude/agentii-kit/\n' >> .gitignore
```

## Claude Code skill-listing budget (P)

Claude Code caps the skill listing it renders into context (a full install logs
`Skill listing over budget … descriptions will be truncated`). That is a host
platform fact, not an install failure — no description change is needed.
