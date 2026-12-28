"""055 `company_lifecycle` report derivation — copied from the spec-077 harness.

CT / FDA / filing event derivation · view model · renderer, with the pin/cache replay
(LLM extraction keyed by input_hash). Read-only: the skill feeds MCP-tool responses in and
gets the per-company JSON / CSV / HTML artifacts out.
"""

from . import view_model  # noqa: F401
