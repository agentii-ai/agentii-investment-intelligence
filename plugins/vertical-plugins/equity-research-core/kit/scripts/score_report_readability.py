#!/usr/bin/env python3
"""The SCORED readability tier for a synthesize report (spec 058 FR-065, T088).

THE OTHER HALF OF A SPLIT, AND THE SPLIT IS THE POINT. `check_report_readability.py` blocks a merge on
four conventions that text can decide. This file holds everything readability needs that structure
**cannot** see — whether the argument is any good, whether the lede is the *right* call, whether the
prose explains or merely describes — and it must never block anything. A reader must not be able to read
"passes the gate" as "reads well", which is why the two are separate programs rather than two sections
of one report.

WHY THE AUTHOR SCORES, AND WHAT THIS PROGRAM DOES INSTEAD. `FR-065` is explicit: *"The author scores
against the rubric as part of the authoring step."* An LLM judge cannot gate a merge, and a mechanical
proxy scored automatically would be a fifth blocking check wearing a rubric's clothes. So this program
does the two things a machine can honestly do:

  1. **Makes the rubric concrete** — it prints each criterion with the objective evidence a scorer needs
     to judge it (prose-to-figure ratio, takeaway lengths, count of claim-bearing sentences). The
     judgement stays with the author; the measurement does not.
  2. **Records the number and notices a regression** — `--score N` records it, `--previous M` compares.
     The consequence is `FR-065`'s: a score below the previous release's MUST be explained in the
     deliverable itself. The trigger is a **regression, not an absolute threshold**, so no score is
     chosen in advance and the first report sets its own baseline.

THE SCORE HAS A NAMED CONSUMER, WHICH IS WHY IT IS ALLOWED TO EXIST. `FR-040` requires that a field
recording a condition either triggers an action or is removed, and a score nobody reads is that defect.
The consumer is the **human reviewer**; the consequence is the explanation above; the record lives in the
report's frontmatter beside the pins (`T091`). There is no threshold, because a threshold with a warning
is what `check_disclaimer.py` was before Check 48 — described in its own comments as the enforcement
point, and invoked by nothing.

EXIT CODES. `0` always, except `2` for a usage error. This tier has no failing state — that is what
"non-blocking" means, and a non-zero exit here would quietly become a gate.

Usage:
    python3 scripts/score_report_readability.py <content.html>
    python3 scripts/score_report_readability.py <content.html> --score 4 --previous 5
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_report_readability as gate  # noqa: E402

#: The rubric. Each entry is (key, question the author answers, what the evidence column shows).
#: The questions are deliberately answerable by a human reading the report and deliberately NOT by this
#: program — that is the test of whether a criterion belongs in this tier.
RUBRIC: tuple[tuple[str, str, str], ...] = (
    (
        "argument",
        "Does each key argument state a call an analyst could disagree with — or merely describe?",
        "claim-bearing sentences per page",
    ),
    (
        "lede",
        "Does the opening state the RIGHT call — the one the evidence actually supports?",
        "length and position of the opening paragraph",
    ),
    (
        "exhibits",
        "Do the exhibit takeaways interpret the figures, or restate them?",
        "words per takeaway, and whether it names the pattern rather than the values",
    ),
    (
        "balance",
        "Is the report prose with evidence in it, or evidence with prose attached?",
        "share of visible text that is prose rather than figure or table",
    ),
    (
        "read-through",
        "Read end to end, does the conclusion follow from the evidence presented?",
        "not measurable — this one is entirely the reviewer's",
    ),
)


#: Spec 072 T057 — the presentation sub-rubric. It judges the DELIVERABLE's
#: editorial design (cover, chapter pyramids, exhibits, density), not the prose.
#: Same contract: the author scores, a regression is explained, nothing blocks.
PRESENTATION_RUBRIC: tuple[tuple[str, str, str], ...] = (
    ("cover", "Does page 1 state the type, the call, the tickers and the date "
              "without reading the body?", "cover zones present; column ratio"),
    ("chapters", "Is every chapter heading a one-sentence conclusion with 2–4 "
                 "evidence-backed pillars?", "headings word count; pillars per chapter"),
    ("exhibits", "Does every exhibit carry a takeaway, source, units and period?",
     "exhibit attribute completeness"),
    ("density", "Is each body page between 65% and 92% full?",
     "measured fill from measure_report.py"),
)


def presentation_evidence(content: str) -> dict[str, object]:
    """Objective presentation measurements; the verdict stays with the author.

    Works on both deliverables: the report's `section.page` and the deck's
    `section.slide` are the unit, so the same rubric scores either output.
    """
    pages = gate.PAGE_RX.findall(content)
    slides = re.findall(r'<section\b[^>]*class="[^"]*\bslide\b[^"]*"[^>]*>.*?</section>',
                        content, re.S | re.I)
    units = pages or slides
    headings = re.findall(r'<h2\b[^>]*data-chapter-heading[^>]*>(.*?)</h2>',
                          content, re.S | re.I)
    if not headings:
        headings = re.findall(r'<h2\b[^>]*class="[^"]*\bslide-title\b[^"]*"'
                              r'[^>]*>(.*?)</h2>', content, re.S | re.I)
    pillars = [len(re.findall(r'\bdata-pillar\b', page, re.I)) for page in units
               if isinstance(page, str) and "data-pillar" in page]
    figures = re.findall(r'<figure\b[^>]*\bdata-exhibit\b[^>]*>', content, re.I)
    if slides and not pages:
        # A slide exhibit carries its provenance in the caption, not in five
        # report attributes; "complete" means it has a source line.
        complete = 0
        for m in re.finditer(r'<figure\b[^>]*\bdata-exhibit\b[^>]*>.*?</figure>',
                             content, re.S | re.I):
            cap = re.search(r"<figcaption\b[^>]*>(.*?)</figcaption>", m.group(0),
                            re.S | re.I)
            if cap and re.search(r"source\s*:|agentii\.ai/v/", cap.group(1), re.I):
                complete += 1
    else:
        complete = sum(1 for f in figures if all(
            re.search(rf'\b{a}\s*=', f, re.I) for a in
            ("data-exhibit-title", "data-exhibit-takeaway", "data-exhibit-source",
             "data-exhibit-units", "data-exhibit-period")))
    return {
        "pages": len(units),
        "format": "deck" if slides and not pages else "report",
        "cover_present": bool(re.search(r'class="[^"]*\bcover\b', content, re.I)),
        "chapters": len(headings),
        "headings_over_30_words": sum(
            1 for h in headings if len(gate.words(gate.text_of(h))) > 30),
        "pillar_count_range": [min(pillars), max(pillars)] if pillars else [0, 0],
        "exhibits": len(figures),
        "exhibits_complete": complete,
        "density_band": "65–92% (measure with measure_report.py)",
    }


def evidence(content: str) -> dict[str, object]:
    """The objective measurements a scorer needs, and nothing that pretends to be a verdict."""
    pages = gate.PAGE_RX.findall(content)
    prose_words = figure_paras = 0
    claim_sentences = 0
    takeaway_lengths: list[int] = []

    for page in pages:
        for para_html in gate.PARA_RX.findall(page):
            text = gate.text_of(para_html)
            if not text:
                continue
            if gate.is_machine_annotation(text):
                continue
            if gate.is_numbers_only(text):
                figure_paras += 1
                continue
            ws = gate.words(text)
            prose_words += len(ws)
            claim_sentences += len(gate.CLAIM_RX.findall(text))

        exhibits = list(gate.EXHIBIT_RX.finditer(page))
        for i, ex in enumerate(exhibits):
            seg = page[ex.end(): exhibits[i + 1].start() if i + 1 < len(exhibits) else len(page)]
            para = gate._first_paragraph_after(seg, 0)
            if para:
                takeaway_lengths.append(len(gate.words(para)))

    return {
        "pages": len(pages),
        "prose_words": prose_words,
        "number_only_paragraphs": figure_paras,
        "claim_bearing_sentences": claim_sentences,
        "claims_per_page": round(claim_sentences / len(pages), 1) if pages else 0,
        "exhibits_with_takeaways": len(takeaway_lengths),
        "median_takeaway_words": (sorted(takeaway_lengths)[len(takeaway_lengths) // 2]
                                  if takeaway_lengths else 0),
    }


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    score = previous = None
    presentation = "--presentation" in argv
    if presentation:
        argv.remove("--presentation")
    pscore = pprevious = None
    out_path = None
    if "--out" in argv:
        i = argv.index("--out")
        out_path = Path(argv[i + 1]); del argv[i:i + 2]
    for flag in ("--score", "--previous", "--presentation-score",
                 "--presentation-previous"):
        if flag in argv:
            i = argv.index(flag)
            value = int(argv[i + 1])
            del argv[i:i + 2]
            if flag == "--score":
                score = value
            elif flag == "--previous":
                previous = value
            elif flag == "--presentation-score":
                pscore = value
                presentation = True
            else:
                pprevious = value
                presentation = True

    if len(argv) != 1:
        print("usage: score_report_readability.py <content.html> [--score N] [--previous N] "
              "[--presentation] [--presentation-score N] [--out PATH]",
              file=sys.stderr)
        return 2

    path = Path(argv[0])
    if not path.is_file():
        print(f"score_report_readability: no such file: {path}", file=sys.stderr)
        return 2

    content = path.read_text(encoding="utf-8")
    ev = evidence(content)

    if presentation:
        pev = presentation_evidence(content)
        if pscore is None:
            print("report presentation — SCORED sub-rubric (non-blocking)\n")
            for key, question, shown in PRESENTATION_RUBRIC:
                print(f"  [{key}] {question}")
                print(f"      evidence: {shown}")
            print("\nMeasured presentation evidence:")
            print(json.dumps(pev, indent=2))
            if score is None:
                return 0
        else:
            if not 1 <= pscore <= 25:
                print(f"score_report_readability: --presentation-score must be 1–25, "
                      f"got {pscore}", file=sys.stderr)
                return 2
            print(f"report presentation — SCORED sub-rubric: {pscore}/25 recorded")
            if pprevious is not None and pscore < pprevious:
                print(f"  ⚠ REGRESSION: {pscore} is below the previous presentation "
                      f"score {pprevious}; explain the drop in the deliverable.")
            if out_path is not None:
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_text(json.dumps(
                    {"score": pscore, "previous": pprevious,
                     "explanation": ""}, indent=2) + "\n", encoding="utf-8")
                print(f"  recorded in {out_path}")
            print(json.dumps(pev, indent=2))
            if score is None:
                return 0

    if score is None:
        print("report readability — SCORED tier (non-blocking)\n")
        print("This tier exists because structure cannot see whether a report is any good. Read the")
        print("report, answer each question on a 1–5 scale, and record the total with --score.\n")
        for key, question, shown in RUBRIC:
            print(f"  [{key}] {question}")
            print(f"      evidence: {shown}")
        print("\nMeasured evidence for this report:")
        for k, v in ev.items():
            print(f"  {k}: {v}")
        print("\nPassing the blocking gate does NOT mean this report reads well. That is this tier.")
        return 0

    if not 1 <= score <= 25:
        print(f"score_report_readability: --score must be 1–25 (five criteria, 1–5 each), got {score}",
              file=sys.stderr)
        return 2

    print(f"report readability — SCORED tier: {score}/25 recorded")
    if previous is not None:
        if score < previous:
            print(
                f"\n  ⚠ REGRESSION: {score} is below the previous release's {previous}.\n"
                f"    FR-065: a drop MUST be explained in the deliverable itself. The trigger is a\n"
                f"    regression, not an absolute threshold — no score was chosen in advance, and this\n"
                f"    report's first score sets its own baseline.")
        elif score > previous:
            print(f"  improved on the previous release ({previous} → {score}).")
        else:
            print(f"  unchanged from the previous release ({previous}).")
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(
            {"score": score, "previous": previous, "explanation": ""},
            indent=2) + "\n", encoding="utf-8")
        print(f"  recorded in {out_path}")
    print(json.dumps(ev, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
