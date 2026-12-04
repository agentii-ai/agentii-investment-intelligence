#!/usr/bin/env python3
"""Spec 067 US2 — page-period selection and the 8-K 2.02 rule.

Consumes 068's `period_mention` shape. Never substitutes the document label or
an LLM label for the page's own period.
"""
from __future__ import annotations

from typing import Any

ROLES = ("reported", "comparative", "guidance", "forecast",
         "subsequent_event", "pro_forma", "discussed")


def _binding_ok(mention: dict[str, Any], bound: dict[str, Any]) -> bool:
    for key in ("page_no", "page_from", "page_to", "node_id"):
        if bound.get(key) is not None and mention.get(key) != bound.get(key):
            return False
    quote = bound.get("source_quote")
    if quote and quote not in (mention.get("source_quote") or ""):
        return False
    return True


def select_period_mention(
    mentions: list[dict[str, Any]],
    *,
    period_role: str | None = None,
    bound: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Select one mention by role or by the figure's bound mention.

    Returns ``None`` when no mention is stated, when the role is unknown, or when
    more than one distinct mention survives (ambiguity is not a silent pick).
    """
    candidates = [m for m in mentions if m.get("role") in ROLES]
    if period_role:
        candidates = [m for m in candidates if m.get("role") == period_role]
    if bound:
        candidates = [m for m in candidates if _binding_ok(m, bound)]
    if len(candidates) == 1:
        return candidates[0]
    if not candidates:
        return None
    # Multiple mentions with the same period_key are one reading; otherwise ambiguous.
    keys = {(m.get("period_key"), m.get("page_no"), m.get("source_quote")) for m in candidates}
    if len(keys) == 1:
        return candidates[0]
    return None


def check_8k_period(
    form_type: str,
    *,
    has_fiscal_period: bool,
    item: str | None = None,
) -> dict[str, Any]:
    """8-K item 2.02 may carry a fiscal candidate; other items must not."""
    form = (form_type or "").upper().replace("-", "").replace(" ", "")
    item_text = str(item).strip() if item is not None else ""
    if form.startswith("8K"):
        if not item_text:
            return {"status": "unmeasured", "verdict": "UNVERIFIED",
                    "reason": "8-K item number is not identified"}
        if item_text == "2.02":
            if has_fiscal_period:
                return {"status": "pass", "verdict": "VERIFIED",
                        "reason": "8-K item 2.02 fiscal candidate is allowed"}
            return {"status": "unmeasured", "verdict": "UNVERIFIED",
                    "reason": "8-K item 2.02 has no fiscal candidate"}
        if has_fiscal_period:
            return {"status": "fail", "verdict": "REFUTED",
                    "reason": f"8-K item {item_text} must not carry a fiscal period"}
        return {"status": "pass", "verdict": "VERIFIED",
                "reason": f"8-K item {item_text} carries no fiscal period"}
    if form.startswith(("5.02", "7.01", "6K")):
        if has_fiscal_period:
            return {"status": "fail", "verdict": "REFUTED",
                    "reason": "5.02/7.01/6-K must not carry a fiscal period"}
        return {"status": "pass", "verdict": "VERIFIED",
                "reason": "no fiscal period on this form"}
    return {"status": "unmeasured", "verdict": "UNVERIFIED",
            "reason": "form family does not define a fiscal-period rule"}


__all__ = ["ROLES", "select_period_mention", "check_8k_period"]
