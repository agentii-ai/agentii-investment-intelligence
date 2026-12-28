"""Configuration and static tables for the 055 `company_lifecycle` derivation.

Everything here is derived from the 055 contracts
(`contracts/company-event-codes.md`, `contracts/company-lifecycle-data-json.md`).
The 077 view-model contract (`contracts/company-lifecycle-view-model.md`) and template copies
are retired to legacy (Round 5, 2026-12-28).
No numbers here are measured values — measured counts are computed at run time.

The skill reads ALL data through agentii MCP tools (FR-D11): this module carries no
local-path or database helpers.
"""

from __future__ import annotations

import re
from pathlib import Path

# --------------------------------------------------------------------------- defaults

COHORT = ["RYTM", "CRNX", "VRDN", "SLNO", "INSM"]
AS_OF = "2026-12-27"

SKILL_DIR = Path(__file__).resolve().parents[2]
ASSETS_DIR = SKILL_DIR / "assets"
# Biotech Stock Review 1.0 generator assets (Round 5): review.html · prepare.js · generate.cjs ·
# entry.html · 新公司空白数据.json. The 077 template copies live in legacy/055-company-lifecycle-077/.
BIOTECH_STOCK_REVIEW_DIR = ASSETS_DIR / "biotech-stock-review"

# --------------------------------------------------------------------------- closed enum

# 055 company-event-codes.md — closed group -> code enum (contract order preserved).
EVENT_CODES: dict[str, list[str]] = {
    "A": [
        "IPO", "DISC", "PREIND", "IND", "IND_R", "IND_OK", "HOLD", "READY", "IRB", "SITE",
        "FPI1", "FPI2", "FPI3", "DOSE", "POC", "ENR2", "ENR3", "END1", "END2", "END3",
        "RESULT1", "RESULT2", "RESULT3", "LOCK", "MID", "MID3", "IIb", "EOP2", "EOP2DOC",
        "SUB", "RECEIPT", "ACCEPT", "ADCOM", "INSPECT", "AD_PLAN", "DAY74", "LATE", "REPLY",
        "IR_REPLY", "IR", "PRE", "DOSSIER", "FULL", "APPROVAL", "CRL", "RESUB", "GOAL_CHANGE",
    ],
    "Q": ["EARNINGS", "FILING"],
    "B": ["ANN", "PRICE", "CLOSE", "SHOE", "ATM"],
    "C": ["LICENSE", "CO_DEV", "EARN", "CASH"],
    "D": ["MA_ANN", "MA_VOTE", "MA_CANCEL", "MA_CLOSE", "LAST", "SUSPEND", "FORM25", "DELIST"],
}

GROUPS = ["A", "Q", "B", "C", "D"]
LISTING_TYPES = ["IPO", "de-SPAC", "reverse_merger", "spin_off"]

# --------------------------------------------------------------------------- CT -> canonical mapping (FR-056 / D5)

# code template uses {phase} digit; `stage` is DD stage numbering (055 event-code contract).
CT_TO_CANONICAL: dict[str, dict] = {
    "CT_POST": {"code": "DISC", "stage": "4.1"},
    "CT_START": {"code": "FPI{phase}", "stage_by_phase": {"1": "5.3", "2": "5.4", "3": "5.7"}},
    "CT_PRIMARY": {"code": "END{phase}", "stage_by_phase": {"1": "5.3", "2": "5.5", "3": "5.7"}},
    "CT_END": {"code": "END{phase}", "stage_by_phase": {"1": "5.3", "2": "5.5", "3": "5.7"}},
    "CT_RESULTS": {"code": "RESULT{phase}", "stage_by_phase": {"1": "5.3", "2": "5.5", "3": "5.8"}},
    "CT_STOP": {"code": "HOLD", "stage": "4.6"},
}

PHASE_DIGIT = {"early_phase_1": 1, "phase_1": 1, "phase_2": 2, "phase_3": 3}
PHASE_4_DIGIT = 3  # phase-3 code family; note carries "phase_4" + coverage gap (no phase-4 codes in enum)
PHASE_LABEL = {1: "Phase 1", 2: "Phase 2", 3: "Phase 3", 4: "Phase 4"}

# DD stage numbers for FDA-side nodes (055 event-code contract: 6.5-6.12 decision stage).
FD_STAGE_APPROVAL = "6.10"
FD_STAGE_CRL = "6.10"
FD_STAGE_TARGET = "6.5"

# --------------------------------------------------------------------------- normalization (D7)

# drug-name cleanup: dose-arm prefixes, radiolabel tags, parenthetical aliases, dosage forms, salt suffixes
DOSE_PREFIX_RE = re.compile(r"^\s*randomized\s*:\s*(?:[\d.]+\s*mg\s+)?", re.I)
RADIOLABEL_RE = re.compile(r"^\s*\[[^\]]+\]\s*-\s*", re.I)
TRAILING_PAREN_RE = re.compile(r"\s*\(([^()]*)\)\s*$")
PAREN_ALIAS_RE = re.compile(r"^\s*([^()]+?)\s*\(([^()]*)\)\s*$")
DOSAGE_FORM_RE = re.compile(
    r"\s+(?:oral\s+solution|oral\s+capsule|oral\s+tablet|tablet|capsule|solution|injection|"
    r"for\s+injection|topical|cream|gel|patch|powder|suspension|extended[-\s]release)\s*$",
    re.I,
)
SALT_SUFFIX_RE = re.compile(
    r"\s+(?:hydrochloride|hcl|sodium|potassium|mesylate|tosylate|fumarate|maleate|tartrate|citrate|"
    r"acetate|phosphate|sulfate|bromide|calcium|magnesium|dihydrate|monohydrate)\s*$",
    re.I,
)
PLACEBO_RE = re.compile(r"\b(placebo|vehicle|sham|comparator)\b", re.I)

# --------------------------------------------------------------------------- extraction (D11)

EXTRACTION_CAPS = {
    "pages_per_doc": 12,          # scan the 8-K body / first pages only (exhibits carry full contracts)
    "quotes_per_code_per_doc": 1,  # first verified quote per (doc, code)
    "candidates_per_ticker": 120,
    "prompt_version": "rules-v1",
}

# labels that make a document a candidate for B / C / D extraction (055 secondary_labels taxonomy)
B_LABELS = {
    "stock_change", "securities_private_placement", "unregistered_sales_3_02",
    "financial_obligation_2_03", "material_agreement_1_01",
}
C_LABELS = {"material_agreement_1_01", "other_events_8_01"}
D_LABELS = {"asset_transaction_2_01", "delisting_3_01", "material_agreement_1_01"}
