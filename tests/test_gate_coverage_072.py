"""Spec 072 T078 — no vacuous gate.

Every gate id in contracts/deck-html.md §8 and the report gate chain must have a
test that proves it FIRES. The map is explicit so deleting a negative test fails
this meta-test, which is the difference between "the gate exists" and "the gate
has been seen to say no".
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(module_name: str):
    path = ROOT / "tests" / f"{module_name}.py"
    spec = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

GATE_TESTS = {
    # report chain
    "report-type": ("test_report_types", "test_unknown_type_lists_the_valid_ids"),
    "surface": ("test_report_types", "test_surface_failure_names_the_surface"),
    "cover": ("test_report_cover", "test_gate_refuses_a_missing_zone"),
    "cover-ratio": ("test_report_cover", "test_gate_refuses_ratio_drift"),
    "cover-motif": ("test_report_cover", "test_gate_refuses_a_motif"),
    "offline": ("test_report_cover", "test_gate_refuses_external_resources"),
    "front-matter-stale": ("test_front_matter_last", "test_stale_body_is_refused"),
    "front-matter-anchor": ("test_front_matter_last",
                            "test_unresolvable_anchor_is_refused"),
    "front-matter-number": ("test_front_matter_last", "test_unmatched_number_is_refused"),
    "front-matter-toc": ("test_front_matter_last", "test_hand_authored_toc_is_refused"),
    "chapter-heading": ("test_chapter_pyramid", "test_label_heading_is_refused"),
    "chapter-pillars": ("test_chapter_pyramid", "test_single_pillar_is_refused"),
    "chapter-evidence": ("test_chapter_pyramid",
                         "test_pillar_without_evidence_is_refused"),
    "chapter-openers": ("test_chapter_pyramid",
                        "test_two_openers_in_one_chapter_are_refused"),
    "chapter-duplicate": ("test_chapter_pyramid",
                          "test_duplicate_chapter_headings_are_refused"),
    "chapter-missing": ("test_chapter_pyramid", "test_missing_required_chapter_is_named"),
    "process-metadata": ("test_chapter_pyramid",
                         "test_reader_facing_process_metadata_is_refused"),
    "exhibit-attribute": ("test_exhibits_density", "test_missing_attribute_is_named"),
    "exhibit-floor": ("test_exhibits_density", "test_exhibit_floor_is_enforced"),
    "chart-units": ("test_exhibits_density",
                    "test_chart_without_units_in_caption_is_refused"),
    "density": ("test_exhibits_density",
                "test_density_fails_when_more_than_ten_percent_are_outside"),
    "overflow": ("test_exhibits_density", "test_overflow_page_is_named"),
    # deck chain (contracts/deck-html.md §8)
    "deck-plan": ("test_deck", "test_missing_plan_is_refused"),
    "deck-grammar": ("test_deck", "test_content_must_follow_its_own_divider"),
    "deck-title": ("test_deck", "test_label_title_is_refused"),
    "deck-exhibit": ("test_deck", "test_content_slide_without_exhibit_is_refused"),
    "deck-divider": ("test_deck", "test_divider_without_its_conclusion_is_refused"),
    "deck-traceability": ("test_deck", "test_exec_summary_needs_three_pillars"),
    "deck-notes": ("test_deck", "test_speaker_notes_must_cover_every_content_slide"),
    "deck-stale": ("test_deck", "test_stale_front_matter_is_refused"),
    "deck-budget": ("test_deck", "test_slide_budget_is_enforced"),
    "deck-order": ("test_deck", "test_plan_numbers_must_be_contiguous"),
    "deck-disclaimer": ("test_report_golden", "test_deck_regenerates_clean"),
    "format-partial": ("test_report_cli", "test_partial_both_is_exit_5_when_the_deck_is_blocked"),
}


@pytest.mark.parametrize("gate,test", sorted(GATE_TESTS.items()))
def test_every_gate_has_a_failing_case(gate, test):
    module_name, function_name = test
    module = _load(module_name)
    fn = getattr(module, function_name, None)
    assert fn is not None, f"{gate}: missing test {module_name}.{function_name}"
    assert callable(fn)
