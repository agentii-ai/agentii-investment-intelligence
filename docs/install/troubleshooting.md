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
