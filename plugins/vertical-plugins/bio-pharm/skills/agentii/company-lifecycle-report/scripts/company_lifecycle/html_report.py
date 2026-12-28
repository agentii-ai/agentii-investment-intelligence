"""Self-contained offline HTML report renderer (FR-016 / FR-021 / FR-022 / contracts/html-report.md).

The renderer is a thin binder over:
- view_model.py — the shared derived view model (schema agentii-company-lifecycle-view/1), built once
  per company from report.json + pending;
- assets/templates/report.html / report.css / report.js — one 055-owned shared base template (structure,
  styling, client script). No per-company template files; only data differs.

The rendered page is a single self-contained HTML file (inline CSS/JS, embedded report JSON, view model
and pending list) — price-free (market_data_stage: none).
"""

from __future__ import annotations

import base64
import html as _html
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import view_model

_TEMPLATE_DIR = Path(__file__).resolve().parents[2] / "assets" / "templates"


def _e(value: Any) -> str:
    return _html.escape(str(value if value is not None else ""), quote=True)


@lru_cache(maxsize=1)
def _template() -> str:
    return (_TEMPLATE_DIR / "report.html").read_text(encoding="utf-8")


@lru_cache(maxsize=1)
def _style() -> str:
    return (_TEMPLATE_DIR / "report.css").read_text(encoding="utf-8")


@lru_cache(maxsize=1)
def _script() -> str:
    return (_TEMPLATE_DIR / "report.js").read_text(encoding="utf-8")


@lru_cache(maxsize=1)
def _brand_logo_uri() -> str:
    raw = (_TEMPLATE_DIR / "agentii-logo.png").read_bytes()
    return "data:image/png;base64," + base64.b64encode(raw).decode("ascii")


# --------------------------------------------------------------------------- HTML fragments from the view model

def _hero_html(view: dict) -> str:
    c = view["company"]
    w = c["window"]
    window_end = c["windowLabel"].split(" → ")[-1]
    return (
        '<header class="hero">'
        '<div class="wrap hero-inner">'
        '<div class="brand-row">'
        '<a class="brand-logo" href="https://agentii.ai/" target="_blank" rel="noopener noreferrer" '
        'aria-label="agentii.ai" title="agentii.ai">'
        f'<img src="{_brand_logo_uri()}" alt="agentii.ai"></a>'
        '<nav class="nav">'
        '<a href="#sec-timeline">Timeline</a>'
        '<a href="#sec-pipeline">Pipeline</a>'
        '<a href="#sec-matrix">Matrix</a>'
        '<a href="#sec-events">Events</a>'
        '<a href="#sec-viewlinks">View links</a>'
        '<a href="#sec-pending">Pending</a>'
        '<a href="#sec-method">Method</a>'
        '</nav></div>'
        f'<h1>{_e(c["name"])} <span class="hero-ticker">{_e(c["ticker"])}</span></h1>'
        '<div class="hero-sub">'
        f'<span class="badge-on-dark">CIK {_e(c["cik"] or "—")}</span>'
        f'<span class="badge-on-dark">{_e(c["exchange"] or "—")}</span>'
        f'<span class="badge-on-dark">{_e(c["listingType"] or "—")}</span>'
        f'<span class="badge-on-dark">as_of {_e(c["as_of"])}</span>'
        f'<span class="hero-note" id="header-boundary">window {_e(w["ipo"] or "—")} → {_e(window_end)}</span>'
        '</div>'
        '</div></header>'
    )


def _key_dates_html(view: dict) -> str:
    parts = []
    for card in view["keyDates"]:
        parts.append(
            f'<div class="kd-card" title="{_e(card["label"] + ": " + card["value"] + " · " + card["sub"])}">'
            f'<div class="kd-label">{_e(card["label"])}</div>'
            f'<div class="kd-value">{_e(card["value"])}</div>'
            f'<div class="kd-sub">{_e(card["sub"])}</div>'
            "</div>"
        )
    return "\n".join(parts)


def _controls_html() -> str:
    groups = "".join(
        f'<label class="chip {g}-chip"><input type="checkbox" class="grp" value="{g}" checked> {g}</label>'
        for g in view_model.GROUPS
    )
    return (
        '<section class="card controls-card">'
        '<div class="controls">'
        '<label class="ctl">Observation date <input type="date" id="obs-date"></label>'
        '<input type="range" id="obs-slider" class="obs-slider" min="0" max="1" step="1" aria-label="Observation day">'
        '<button id="obs-prev" class="btn ghost" title="Previous day">◀</button>'
        '<button id="obs-next" class="btn ghost" title="Next day">▶</button>'
        '<button id="obs-reset" class="btn ghost">Reset</button>'
        '<span id="view-toggle" class="seg">'
        '<button id="view-announcement" class="active" data-view="announcement">Announcement view</button>'
        '<button id="view-actual" data-view="actual">Actual-date view</button>'
        '</span>'
        f'<span id="group-filters">{groups}</span>'
        '<span class="ctl search"><input type="search" id="event-search" placeholder="Search events…"></span>'
        '<span class="ctl-acts">'
        '<button id="download-json" class="btn">Export JSON</button>'
        '<button id="download-csv" class="btn">Export filtered CSV</button>'
        '<a class="btn link" href="template.json" download>Blank template</a>'
        '</span>'
        '</div>'
        '<div class="ctl-foot"><span id="visible-count" class="muted"></span>'
        '<span class="muted"> · observation-date view filters by announcement ≤ date; actual-date view orders '
        'the same disclosed set by actual · header boundary stays visible</span></div>'
        '</section>'
    )


def _kpis_html(view: dict) -> str:
    return "".join(
        f'<div class="kpi"><div class="kpi-num">{_e(k["value"])}</div>'
        f'<div class="kpi-lab">{_e(k["label"])}</div><div class="kpi-sub">{_e(k["sub"])}</div></div>'
        for k in view["kpis"]
    )


def _ticks_html(view: dict) -> str:
    return "".join(
        f'<span class="tl-tick" style="left:{t["pct"]}%">{_e(t["label"])}</span>'
        for t in view["axis"]["ticks"]
    )


def _event_tracks_html(view: dict) -> str:
    ticks = _ticks_html(view)
    lanes = []
    total = 0
    pre_total = 0
    for g in view["groups"]:
        key = g["key"]
        lane = view["timeline"].get(key) or {"count": 0, "preCount": 0, "dots": [], "annotations": []}
        total += lane["count"]
        pre_total += int(lane.get("preCount") or 0)
        event_views = (view.get("viewLinks") or {}).get("eventViews") or {}
        dot_parts = []
        for d in lane["dots"]:
            links = event_views.get(d["id"]) or []
            if links:
                lk = links[0]
                dot_parts.append(
                    f'<a class="ev-dot g{key}" href="{_e(lk["url"])}" target="_blank" '
                    f'rel="noopener noreferrer" data-id="{_e(d["id"])}" data-g="{key}" '
                    f'style="left:{d["left"]}%" '
                    f'title="{_e(d["title"] + " · open " + lk["label"] + " (" + lk.get("basis_label", "") + ") in agentii.ai view (new tab)")}"></a>'
                )
            else:
                dot_parts.append(
                    f'<span class="ev-dot g{key}" data-id="{_e(d["id"])}" data-g="{key}" '
                    f'style="left:{d["left"]}%" '
                    f'title="{_e(d["title"] + " · click to focus in events table")}"></span>'
                )
        dots = "".join(dot_parts)
        ann_parts = []
        for a in lane.get("annotations") or []:
            links = event_views.get(a["id"]) or []
            cls = f"ev-ann g{key}"
            if a["left"] < 7:
                cls += " edge-l"
            elif a["left"] > 93:
                cls += " edge-r"
            style = f'left:{a["left"]}%;top:{2 + 15 * int(a.get("level", 0))}px'
            if links:
                lk = links[0]
                ann_parts.append(
                    f'<a class="{cls}" href="{_e(lk["url"])}" target="_blank" rel="noopener noreferrer" '
                    f'data-id="{_e(a["id"])}" data-g="{key}" style="{style}" '
                    f'title="{_e(a["title"] + " · open " + lk["label"] + " (" + lk.get("basis_label", "") + ") in agentii.ai view (new tab)")}">'
                    f'{_e(a["text"])}</a>'
                )
            else:
                ann_parts.append(
                    f'<span class="{cls}" data-id="{_e(a["id"])}" data-g="{key}" style="{style}" '
                    f'title="{_e(a["title"] + " · click to focus in events table")}">{_e(a["text"])}</span>'
                )
        anns = "".join(ann_parts)
        pre = int(lane.get("preCount") or 0)
        pre_html = (
            f' <span class="pre-count" title="{pre} events before 2022-01-01 '
            f'(off chart; see events table)">+{pre} pre-2022</span>'
        ) if pre else ""
        lanes.append(
            f'<div class="tl-lane" data-group="{key}">'
            f'<div class="tl-label"><span class="grp-badge g{key}">{key}</span> '
            f'<span class="tl-name" title="{_e(g["label"])}">{_e(g.get("short") or g["label"])}</span> '
            f'<span class="tl-count"><b id="lane-count-{key}">{lane["count"]}</b>{pre_html}</span></div>'
            f'<div class="tl-strip">{anns}{dots}</div>'
            "</div>"
        )
    pre_total_html = (
        f' <span class="pre-count" title="earlier events remain in the events table">'
        f'+{pre_total} pre-2022</span>'
    ) if pre_total else ""
    return (
        '<div class="tl-wrap">'
        f'<div class="tl-axis-row"><div class="tl-label muted">events on axis: '
        f'<b id="track-total">{total}</b>{pre_total_html}</div>'
        f'<div class="tl-axis">{ticks}</div></div>'
        + "".join(lanes)
        + "</div>"
    )


def _categories_html(view: dict) -> str:
    cards = []
    for g in view["groups"]:
        key, color = g["key"], g["color"]
        codes = " ".join(
            f'<span class="code-pill">{_e(c["code"])} <b>{c["count"]}</b></span>' for c in g["codes"]
        ) or '<span class="muted">no events</span>'
        cards.append(
            f'<div class="cat-card g{key}-bd" style="border-top-color:{color}">'
            f'<div class="cat-head"><span class="grp-badge g{key}" style="background:{color}">{key}</span>'
            f'<span class="cat-name">{_e(g["label"])}</span>'
            f'<span class="cat-count">{g["count"]}</span></div>'
            f'<div class="cat-desc">{_e(g["desc"])}</div>'
            f'<div class="cat-codes">{codes}</div>'
            "</div>"
        )
    return "".join(cards)


def _legend_html(items: list[dict]) -> str:
    return '<div class="legend">' + "".join(
        f'<span class="lg"><i class="{it["cls"]}"></i>{_e(it["label"])}</span>' for it in items
    ) + "</div>"


def _program_progress_html(view: dict) -> str:
    pp = view["programProgress"]
    rows = pp["rows"]
    if not rows:
        return '<p class="muted">No programs derived from CT trials.</p>' + _legend_html(pp["legend"])
    stage_count = len(pp["stageLabels"])
    short_labels = ["Pre", "Ph 1", "Ph 2", "Ph 3", "Filed"]
    strip = "".join(
        f'<span class="pstage-chip pstage-{s["idx"]}"><i></i>{_e(s["label"])} <b>{s["count"]}</b></span>'
        for s in pp.get("summary") or []
    )
    out = ['<div class="pstage-strip">' + strip + '</div>', '<div class="prog-list">']
    program_cards = (view.get("viewLinks") or {}).get("programCards") or {}
    for r in rows:
        card = program_cards.get(r["id"])
        card_html = (
            f' <a class="vdrug" href="{_e(card["url"])}" target="_blank" rel="noopener noreferrer" '
            f'title="{_e("Open drug knowledge card " + card["name"] + " (" + card["chembl_id"] + ") in agentii.ai view (new tab)")}">'
            f'card ↗</a>'
        ) if card else ""
        segs = "".join(
            f'<span class="pstep {"on" if i <= r["stageIdx"] else ""} '
            f'{"cur" if i == r["stageIdx"] else ""}"></span>'
            for i in range(stage_count)
        )
        step_labels = "".join(
            f'<span class="{"cur" if i == r["stageIdx"] else ""}">{_e(short_labels[i] if i < len(short_labels) else pp["stageLabels"][i])}</span>'
            for i in range(stage_count)
        )
        marks = "".join(
            f'<span class="pmark" style="left:{m["left"]}%" title="{_e(m["title"])}"></span>'
            for m in r["marks"]
        )
        dots = "".join(
            f'<span class="pdot" style="left:{d["left"]}%" title="{_e(d["title"])}"></span>'
            for d in r["dots"]
        )
        route = r["route"] + (f' · {r["application"]}' if r["application"] else "")
        out.append(
            '<div class="prog-row">'
            f'<div class="prog-id">{_e(r["id"])}</div>'
            f'<div class="prog-name"><b>{_e(r["drug"])}{card_html}</b><span>{_e(r["indication"])}</span></div>'
            f'<div class="prog-route badge">{_e(route)}</div>'
            '<div class="prog-bars">'
            f'<div class="prog-steps">{segs}</div>'
            f'<div class="step-labels">{step_labels}</div>'
            f'<div class="prog-strip"><div class="prog-marks">{marks}</div><div class="prog-dots">{dots}</div></div>'
            '</div>'
            f'<div class="prog-meta"><span class="ps-label">{_e(r["stageLabel"])}</span>'
            f'<span class="ps-last">{r["count"]} milestones · {_e(r["last"])}</span></div>'
            "</div>"
        )
    out.append("</div>")
    return "\n".join(out) + _legend_html(pp["legend"])


def _trial_gantt_html(view: dict) -> str:
    tg = view["trialGantt"]
    rows = tg["rows"]
    if not rows:
        return '<p class="muted">No trial records in this report.</p>'
    ticks = _ticks_html(view)
    out = [f'<div class="gantt"><div class="gantt-head"><div></div><div class="tl-axis">{ticks}</div><div></div></div>']
    for r in rows:
        bar = ""
        if r.get("preAxis"):
            bar = (f'<div class="gbar pre-axis" style="left:0%;width:1.4%" '
                   f'title="{_e("completed before 2022-01-01 · " + r["name"] + " · " + r["dates"])}"></div>')
        elif r["left"] is not None:
            prefix = "starts before 2022-01-01 · " if r.get("clippedStart") else ""
            bar = (f'<div class="gbar {r["phaseClass"]}" style="left:{r["left"]}%;width:{r["width"]}%" '
                   f'title="{_e(prefix + r["name"] + " · " + r["dates"])}"></div>')
        mks = "".join(
            f'<span class="gmk {m["cls"]}" style="left:{m["left"]}%" title="{_e(m["title"])}"></span>'
            for m in r["markers"]
        )
        out.append(
            '<div class="gantt-row">'
            f'<div class="gname" title="{_e(r["name"] + " · " + r["nct"] + " · " + r["dates"])}">'
            f'<span class="gname-t">{_e(r["name"])}</span>'
            f'<span class="g-phase">{_e(r["phase"])}</span></div>'
            f'<div class="gplot">{bar}{mks}</div>'
            f'<div class="gdates" title="{_e(r["dates"])}">{_e(r["dates"])}</div>'
            "</div>"
        )
    out.append("</div>" + _legend_html(tg["legend"]))
    return "\n".join(out)


def _state_class(state: str) -> str:
    key = (state or "").strip().lower().replace(" ", "-")
    return "st-" + key if key else "st-warn"


def _matrix_html(view: dict) -> str:
    mx = view["matrix"]
    if not mx["rows"]:
        return '<p class="muted">No pipeline matrix rows.</p>'
    head_cells = ['<th>Program</th><th>Drug</th><th>Indication</th>']
    head_cells += [f"<th>{_e(s)}</th>" for s in mx["crossSectionLabels"]]
    rows = []
    for prog in mx["rows"]:
        cells = []
        for c in prog["cells"]:
            flags = "".join(
                f'<span class="flag{" ok" if f == "not approved" else ""}">{_e(f)}</span>'
                for f in c["flags"]
            )
            if c["coverageGap"]:
                cells.append(
                    '<td class="mx-cell gap"><div class="mx-date">—</div>'
                    f'<div class="mx-state st-coverage-gap">coverage_gap</div>'
                    f'<div class="mx-flags">{flags}</div></td>'
                )
                continue
            state = c["state"]
            dec = "".join(
                f'<span class="dec">{_e((d["outcome"] + " " + d["date"] + " " + d["application"]).strip())}</span>'
                for d in c["decisions"]
            )
            cells.append(
                f'<td class="mx-cell"><div class="mx-date">{_e(c["date"] or "—")}</div>'
                f'<div class="mx-state {_state_class(state)}">{_e(state)}</div>'
                f'<div class="mx-flags">{flags}{dec}</div></td>'
            )
        rows.append(
            "<tr>"
            f'<td><b>{_e(prog["program"])}</b></td>'
            f'<td>{_e(prog["drug"])}</td>'
            f'<td>{_e(prog["indication"])}</td>'
            + "".join(cells) + "</tr>"
        )
    return (
        '<div class="mx-scroll"><table class="mx-table"><thead><tr>'
        + "".join(head_cells) + "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>"
    )


def _matrix_snapshot_html(view: dict) -> str:
    summary = view["matrix"].get("summary") or []
    if not summary:
        return ""
    cards = []
    for s in summary:
        chips = "".join(
            f'<span class="mx-state {_state_class(st["state"])}">{_e(st["state"])} <b>{st["count"]}</b></span>'
            for st in s["states"]
        )
        flags = " ".join(f'<span class="flag">{_e(f["flag"])} {f["count"]}</span>' for f in s["flags"])
        foot_bits = [f'{s["total"]} programs']
        if s["decisions"]:
            foot_bits.append(f'{s["decisions"]} FDA decision{"s" if s["decisions"] != 1 else ""}')
        cards.append(
            '<div class="mx-snap-card">'
            f'<div class="mx-snap-title">{_e(s["label"])} '
            f'<span class="mx-snap-date">{_e(s.get("date") or "—")}</span></div>'
            f'<div class="mx-snap-chips">{chips}</div>'
            f'<div class="mx-snap-foot">{" · ".join(foot_bits)}</div>'
            + (f'<div class="mx-flags">{flags}</div>' if flags else "")
            + '</div>'
        )
    return '<div class="mx-snap">' + "".join(cards) + '</div>'


def _measures_html(view: dict) -> str:
    ms = view["measures"]
    cards = "".join(
        f'<div class="meas-card"><div class="meas-num">{_e(c["value"])}</div>'
        f'<div class="meas-lab">{_e(c["label"])}</div><div class="meas-sub">{_e(c["sub"])}</div></div>'
        for c in ms["cards"]
    )
    max_days = max([abs(int(s["days"])) for s in ms["samples"]] or [1]) or 1
    samples = "".join(
        f'<div class="meas-row" title="{_e(s["title"])}">'
        f'<span class="meas-id">{_e(s["id"])}</span>'
        f'<div class="meas-bar"><i style="width:{round(abs(int(s["days"])) / max_days * 100, 1)}%"></i></div>'
        f'<b>D{int(s["days"]):+d}</b>'
        f'<span class="meas-title">{_e(s["title"])}</span></div>'
        for s in ms["samples"]
    )
    tail = (
        '<div class="meas-samples">'
        '<div class="muted">Earliest listing-relative days (Day 0 = IPO; negative = before IPO)</div>'
        f'<div class="meas-rows">{samples}</div></div>'
    ) if samples else ""
    return '<div class="meas-grid">' + cards + "</div>" + tail


def _method_html(view: dict) -> str:
    m = view["method"]
    notes = "".join(
        f'<div class="meth-card"><div class="meth-t">{_e(n["title"])}</div>'
        f'<div class="meth-d">{_e(n["text"])}</div></div>'
        for n in m["notes"]
    )
    src_max = max([s["count"] for s in m["evidenceSources"]] or [1]) or 1
    kind_rows = "".join(
        f'<div class="src-row"><span class="src-name"><code>{_e(s["kind"])}</code></span>'
        f'<div class="src-bar"><i style="width:{round(s["count"] / src_max * 100, 1)}%"></i></div>'
        f'<b class="src-n">{s["count"]}</b></div>'
        for s in m["evidenceSources"]
    )
    ptypes = " ".join(
        f'<span class="pill">{_e(p["type"])} <b>{p["count"]}</b></span>' for p in m["pendingTypes"]
    ) or '<span class="muted">none</span>'
    links = " · ".join(f'<a href="{_e(link["href"])}">{_e(link["label"])}</a>' for link in m["links"])
    return (
        '<div class="meth-grid">' + notes + "</div>"
        '<div class="meth-bottom">'
        f'<div class="meth-box"><div class="meth-t">Evidence sources ({m["eventCount"]} events)</div>'
        f'<div class="src-bars">{kind_rows}</div></div>'
        f'<div class="meth-box"><div class="meth-t">Pending verification ({m["pendingCount"]} items)</div>'
        f'<div class="pt-pills">{ptypes}</div>'
        f'<div class="meth-links">{links}</div>'
        '</div></div>'
    )


def _highlights_html(view: dict) -> str:
    return "".join(
        f'<div class="hl-card"><span class="hl-num">{i + 1:02d}</span>'
        f'<div class="hl-text">{_e(text)}</div></div>'
        for i, text in enumerate(view.get("highlights") or [])
    )


def _disclosure_html(view: dict) -> str:
    dt = view.get("disclosureTiming") or {"total": 0, "buckets": [], "examples": []}
    max_count = max([b["count"] for b in dt.get("buckets") or []] or [1]) or 1
    rows = "".join(
        f'<div class="disc-row"><span>{_e(b["label"])}</span>'
        f'<div class="disc-bar{" late" if b.get("late") else ""}" title="{_e(b["desc"])}">'
        f'<i style="width:{round(b["count"] / max_count * 100, 1)}%"></i></div>'
        f'<b>{b["count"]}</b></div>'
        for b in dt.get("buckets") or []
    )
    examples = "".join(
        f'<div><b>{_e(x["code"])} · {_e(x["id"])}</b> actual {_e(x["actual"])} → announcement '
        f'{_e(x["announcement"])} <b>+{x["lag"]} d</b> · {_e(x["label"])}</div>'
        for x in dt.get("examples") or []
    ) or '<div class="muted">no late disclosures</div>'
    return (
        '<div class="disc-grid">'
        f'<div><div class="disc-sum">announcement − actual over {dt.get("total", 0)} paired events '
        '(negative = disclosed before the actual date; same-day included)</div>'
        f'<div class="disc-bars">{rows}</div></div>'
        f'<div class="disc-ex"><div class="meth-t">Largest late disclosures</div>{examples}</div>'
        '</div>'
    )


def _view_links_html(view: dict) -> str:
    vl = view.get("viewLinks") or {}
    base = vl.get("base") or []
    docs = vl.get("documents") or []
    base_html = "".join(
        f'<a class="vcard" href="{_e(b["url"])}" target="_blank" rel="noopener noreferrer">'
        f'<span class="vcard-t">{_e(b["label"])}</span>'
        f'<span class="vcard-d">{_e(b["desc"])}</span>'
        f'<span class="vcard-a">open ↗</span></a>'
        for b in base
    )
    doc_html = "".join(
        f'<a class="vchip" href="{_e(d["url"])}" target="_blank" rel="noopener noreferrer" '
        f'title="{_e("events " + ", ".join(d["events"]))}">'
        f'<b>{_e(d["citation_id"])}</b> p.{d["page"]}'
        f'<span class="vcount">{len(d["events"])}</span></a>'
        for d in docs
    ) or '<span class="muted">no document citations in this report</span>'
    stats = vl.get("pageStats") or []
    stats_html = " · ".join(f'{_e(s["label"])} {s["count"]}' for s in stats)
    stats_line = f'<div class="vl-stats">Page resolution: {stats_html}</div>' if stats_html else ""
    drug_cards = vl.get("drugCards") or []
    dc_html = "".join(
        f'<a class="vchip vdrug" href="{_e(c["url"])}" target="_blank" rel="noopener noreferrer" '
        f'title="{_e("programs " + ", ".join(c["programs"]) + " · drug labels " + ", ".join(c["drug_labels"]))}">'
        f'<b>{_e(c["chembl_id"])}</b> <span class="vsub">{_e(c["name"])}</span>'
        f'<span class="vcount">{len(c["programs"])}</span></a>'
        for c in drug_cards
    )
    dc_block = (
        f'<div class="vl-sub">Drug knowledge cards (matched program drugs → /v/CHEMBL…/med1/page1)</div>'
        f'<div class="vchips">{dc_html}</div>'
    ) if drug_cards else ""
    dc_meta = f' · {len(drug_cards)} drug cards' if drug_cards else ""
    dc_note = (
        'Drug-knowledge cards open at /v/CHEMBL{id}/med1/page1 for the program drugs matched to '
        'pipeline.drug_knowledge.'
        if drug_cards else
        'No program drug matched pipeline.drug_knowledge in this run, so no drug-knowledge card links are attached.'
    )
    return (
        '<div class="vl-grid">'
        f'<div class="vl-card"><div class="vl-title">Document citations '
        f'<span class="vl-meta">{vl.get("documentCount", 0)} citations · '
        f'{vl.get("linkedEventCount", 0)} events{dc_meta}</span></div>'
        f'<div class="vchips">{doc_html}</div>{stats_line}</div>'
        '<div class="vl-card"><div class="vl-title">Drug knowledge cards &amp; universe snapshots</div>'
        f'<div class="vcards">{base_html}</div>{dc_block}'
        '<div class="vl-note">Every link opens an agentii.ai view page in a new browser tab using the citation '
        'contract https://agentii.ai/v/{owner}/{citation_id}/{page} (owner = ticker). '
        f'{dc_note} Clinical-trial dossier cards are not yet available under /v, so trial rows keep their '
        'ClinicalTrials.gov source text and trial-related events link to their SEC / transcript citations '
        'here.</div>'
        '</div></div>'
    )


# --------------------------------------------------------------------------- page assembly

_LOCAL_PATH_PREFIXES = ("/Users/frank/A/agenzym/",)


def _sanitize_local_paths(obj):
    """Strip local workspace paths from the embedded copy (brand/UI hygiene; report.json is unchanged)."""
    if isinstance(obj, str):
        out = obj
        for prefix in _LOCAL_PATH_PREFIXES:
            if prefix in out:
                out = out.replace(prefix, "")
        return out
    if isinstance(obj, list):
        return [_sanitize_local_paths(v) for v in obj]
    if isinstance(obj, dict):
        return {k: _sanitize_local_paths(v) for k, v in obj.items()}
    return obj


def render_report_html(report: dict, pending: list[dict], page_map: dict | None = None,
                       drug_knowledge: list[dict] | None = None) -> str:
    view = view_model.build(report, pending, page_map=page_map, drug_knowledge=drug_knowledge)
    c = view["company"]
    report_embed = _sanitize_local_paths(report)
    payload = json.dumps(
        {
            "report": report_embed,
            "pending": _sanitize_local_paths(pending),
            "view": view,
            "meta": {"start": view["axis"]["start"], "end": view["axis"]["end"], "as_of": c["as_of"]},
        },
        ensure_ascii=False, sort_keys=True,
    ).replace("</", "<\\/")

    body = [
        _hero_html(view),
        '<main class="wrap">',
        '<section class="keydates">' + _key_dates_html(view) + '</section>',
        _controls_html(),
        '<section class="kpi-row">' + _kpis_html(view) + '</section>',
        '<section class="card" id="sec-highlights"><div class="sec-head">'
        '<div class="sec-title">Review highlights</div>'
        '<div class="sec-sub">auto-derived facts from this report (no price, no predictions)</div></div>'
        '<div class="hl-grid">' + _highlights_html(view) + '</div></section>',
        '<section class="card" id="sec-timeline">'
        '<div class="sec-head"><div class="sec-title">Event timeline — four categories</div>'
        f'<div class="sec-sub">dots annotated with code + date · click a linked dot/label (↗) to open its '
        f'agentii.ai view page in a new tab; unlinked dots focus the event row · axis '
        f'{_e(view["axis"]["start"])} → {_e(view["axis"]["end"])} (SEC filing text starts 2022-01-01; '
        f'pre-2022 events stay in the events table and are listed as +pre-2022)</div></div>'
        '<div id="event-tracks">' + _event_tracks_html(view) + '</div>'
        '<div class="chart-block"><div class="block-title">Event density by year and group</div>'
        '<div id="density-chart" class="density"></div>'
        '<div class="density-legend">' + "".join(
            f'<span class="dls"><i style="background:{g["color"]}"></i>{g["key"]} · {_e(g["short"])}</span>'
            for g in view["groups"]
        ) + '</div></div>'
        '</section>',
        '<section class="card" id="sec-categories"><div class="sec-head"><div class="sec-title">Event categories</div>'
        '<div class="sec-sub">closed lifecycle event enum · A / Q / B / C / D</div></div>'
        '<div class="cat-grid">' + _categories_html(view) + '</div>'
        '</section>',
        '<section class="card" id="sec-disclosure"><div class="sec-head">'
        '<div class="sec-title">Disclosure vs actual timing</div>'
        '<div class="sec-sub">announcement date − actual date · price-free timing view (no price series)</div></div>'
        + _disclosure_html(view) + '</section>',
        '<section class="card" id="sec-pipeline">'
        '<div class="sec-head"><div class="sec-title">Pipeline progress — programs</div>'
        f'<div class="sec-sub">5-stage progress bar per program · milestone ticks (above bar) · CT timeline '
        f'dots on {_e(view["axis"]["start"])} → {_e(view["axis"]["end"])} (below bar) with code + date '
        f'tooltips</div></div>'
        + _program_progress_html(view) + '</section>',
        '<section class="card" id="sec-trial-gantt"><div class="sec-head"><div class="sec-title">Trial Gantt — CT registrations</div>'
        f'<div class="sec-sub">axis {_e(view["axis"]["start"])} → {_e(view["axis"]["end"])} · bar: start → '
        f'primary completion / completion (clamped to axis; pre-2022-only trials shown as a left-edge tick) · '
        f'markers: DISC · FPI · END · RESULT · HOLD</div></div>' + _trial_gantt_html(view) + '</section>',
        '<section class="card" id="sec-matrix"><div class="sec-head">'
        '<div class="sec-title">Pipeline matrix — four cross-sections</div>'
        '<div class="sec-sub">per program: state per cross-section · flags (not approved / terminated / '
        'insufficient public disclosure) · FDA decisions</div></div>'
        + _matrix_snapshot_html(view)
        + '<div id="pipeline-matrix">' + _matrix_html(view) + '</div></section>',
        '<section class="card" id="sec-events"><div class="sec-head"><div class="sec-title">Events</div>'
        '<div class="sec-sub">every row carries the 18 lifecycle fields + evidence (source kind · field · '
        'locator · quote)</div></div>'
        '<div class="table-scroll"><table id="detail-table" class="ev-table">'
        '<thead><tr><th>id</th><th>group</th><th>code</th><th>label</th><th>stage</th><th>project</th>'
        '<th>actual</th><th>announcement</th><th>target</th><th>netM</th><th>cashM</th><th>note</th>'
        '<th>source</th><th>agentii view</th></tr></thead><tbody id="detail-body"></tbody></table></div></section>',
        '<section class="card" id="sec-viewlinks"><div class="sec-head">'
        '<div class="sec-title">agentii.ai view references</div>'
        '<div class="sec-sub">open agentii.ai/v/… in a new tab · document citations from this report + drug &amp; '
        'device universe snapshots</div></div>'
        + _view_links_html(view) + '</section>',
        '<section class="card" id="sec-pending"><div class="sec-head"><div class="sec-title">Pending verification</div>'
        '<div class="sec-sub">missing dates · source conflicts · undisclosed amounts · verification scope</div></div>'
        '<div id="pending-panel"><table class="pending-table"><thead><tr>'
        '<th>type</th><th>event</th><th>field</th><th>detail</th></tr></thead>'
        '<tbody id="pending-body"></tbody></table></div></section>',
        '<section class="card" id="sec-measures"><div class="sec-head">'
        '<div class="sec-title">Computed measures</div>'
        '<div class="sec-sub">listing-relative day · disclosure lag · stage duration · M&amp;A duration</div></div>'
        '<div id="measures">' + _measures_html(view) + '</div></section>',
        '<section class="card" id="sec-method"><div class="sec-head">'
        '<div class="sec-title">Method &amp; data lineage</div>'
        '<div class="sec-sub">rules behind the report · evidence sources · file links</div></div>'
        + _method_html(view) + '</section>',
        '<footer class="foot">Generated by <a href="https://agentii.ai/" target="_blank" '
        'rel="noopener noreferrer">agentii.ai</a> · as_of ' + _e(c["as_of"]) +
        ' · read-only on the platform · price-free · self-contained (no external requests).'
        '</footer>',
        '</main>',
    ]

    page = (_template()
            .replace("__TITLE__", _e(c["title"]))
            .replace("__STYLE__", _style())
            .replace("__BODY__", "\n".join(body))
            .replace("__PAYLOAD__", payload)
            .replace("__SCRIPT__", _script()))
    return page
