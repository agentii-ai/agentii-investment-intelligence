#!/usr/bin/env python3
"""measure_report.py — Chrome real-layout measurement (spec 072 T014/T035/T055).

The gate chain runs on source HTML, which cannot answer the questions a reader
actually asks: how wide are the cover columns, does the right rail fit, how full
is each page, is the slide 16:9? This module renders the *assembled* deliverable
in headless Chrome, injects a small measurement script, and reads the resulting
geometry back out of `--dump-dom`.

Measured contract (contracts/report-html.md / deck-html.md):
  cover    two columns, left/right width ratio 1.618 ± 0.06, required zones
           present, right column no taller than the cover, no motif
  pages    per-page fill from the last content element's bottom; a body page
           outside 65–92% is a density finding; content past the page bottom is
           an overflow finding
  slides   every slide is 16:9 (720 × 405 pt), no content past the bottom
  offline  no external <img src>, <script src> or <link href>

Exit codes: 0 clean · 1 assembled artifact missing · 3 Chrome missing.
Measurement is the gate; `check_page_overflow.py` stays the `approximate`
fallback used only when Chrome is absent.
"""
from __future__ import annotations

import html as _html
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import render_report

GOLDEN = 1.618
GOLDEN_TOL = 0.06
PAGE_FILL_MIN = 0.65
PAGE_FILL_MAX = 0.92
DENSITY_TOLERATED_SHARE = 0.10


class MeasureError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


# The measurement script is deliberately dependency-free and synchronous: it
# runs after layout at end of body, and writes one JSON object into a <pre> the
# caller reads back from --dump-dom. It never modifies the rendered document
# beyond that pre element.
_MEASURE_SCRIPT = r"""
<script id="agentii-measure-script">
(function () {
  function rect(el) {
    var r = el.getBoundingClientRect();
    return {x: r.x, y: r.y, w: r.width, h: r.height, bottom: r.bottom};
  }
  function text(el) { return (el.textContent || "").trim(); }
  var chromeClasses = ["sheet-head", "sheet-foot", "page-mark", "stale-bar",
                       "draft-banner", "nav-band", "reg", "print-center",
                       "print-hint", "no-print"];
  function isChrome(el) {
    for (var i = 0; i < chromeClasses.length; i++) {
      if (el.classList && el.classList.contains(chromeClasses[i])) return true;
    }
    return false;
  }
  var artifact = (document.body && document.body.getAttribute("data-artifact")) ||
                 document.documentElement.getAttribute("data-artifact") || "report";
  var out = {
    artifact: artifact,
    viewport: {w: window.innerWidth, h: window.innerHeight},
    pages: [], slides: [], cover: null, external: [], motif: false,
    problems: []
  };
  Array.prototype.forEach.call(document.querySelectorAll("section.page"), function (p, i) {
    var r = rect(p);
    var bottom = r.y;
    var kids = p.children;
    for (var k = 0; k < kids.length; k++) {
      var el = kids[k];
      if (isChrome(el)) continue;
      var kr = el.getBoundingClientRect();
      if (kr.height > 0 && kr.bottom > bottom) bottom = kr.bottom;
    }
    var fill = r.h > 0 ? (bottom - r.y) / r.h : 0;
    var overflow = (p.scrollHeight > p.clientHeight + 1) || (bottom > r.bottom + 1);
    out.pages.push({
      page: parseInt(p.getAttribute("data-report-page") || String(i + 1), 10),
      chapter: p.getAttribute("data-chapter") || null,
      height: r.h, content_bottom: bottom - r.y, fill: fill,
      overflow: overflow
    });
  });
  var cover = artifact === "report" ? document.querySelector(".cover") : null;
  if (cover) {
    var cr = rect(cover);
    var left = document.querySelector(".cover-left");
    var right = document.querySelector(".cover-right");
    // cover-pin is optional: a typed report need not sit under a thesis
    // constitution, and an em dash there reads as missing data.
    var req = ["cover-kicker", "cover-title", "cover-claim", "cover-takeaways",
               "cover-changed",
               "cover-dateline", "cover-sector", "cover-logo", "cover-company",
               "cover-ticker", "cover-badge", "cover-versions", "cover-generated",
               "cover-as-of", "cover-readability", "cover-universe"];
    var missing = req.filter(function (id) { return !document.getElementById(id); });
    var lr = left ? rect(left) : null;
    var rr = right ? rect(right) : null;
    var bg = window.getComputedStyle(cover).backgroundImage || "none";
    var elements = {};
    req.forEach(function (id) { elements[id] = !!document.getElementById(id); });
    var textIds = ["cover-title", "cover-claim", "cover-takeaways", "cover-dateline",
                   "cover-sector", "cover-company", "cover-ticker", "cover-badge",
                   "cover-versions", "cover-readability"];
    var empty = textIds.filter(function (id) {
      var el = document.getElementById(id);
      return el && !(el.textContent || "").trim();
    });
    out.cover = {
      height: cr.h,
      left: lr, right: rr,
      columns: lr && rr ? [{name: "left", width: lr.w},
                           {name: "right", width: rr.w}] : [],
      elements: elements,
      empty: empty,
      ratio: (lr && rr && rr.w > 0) ? lr.w / rr.w : null,
      left_share: (lr && rr && (lr.w + rr.w) > 0) ? lr.w / (lr.w + rr.w) : null,
      missing: missing,
      right_fits: (rr && cr.h > 0) ? rr.h <= cr.h + 1 : false,
      motif: !!document.querySelector(".cover-motif, [data-cover-motif]") ||
             bg !== "none"
    };
  }
  // FR-043: characters per rendered line, measured from real line boxes. Only
  // text nodes long enough to wrap are sampled; the median resists a short
  // heading or a one-word line.
  var lineSamples = [];
  function firstTextNode(el) {
    var walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT, null);
    var n;
    while ((n = walker.nextNode())) {
      if ((n.nodeValue || "").trim().length > 40) return n;
    }
    return null;
  }
  var paras = document.querySelectorAll("section.page[data-chapter] p");
  for (var pi = 0; pi < Math.min(paras.length, 10); pi++) {
    var node = firstTextNode(paras[pi]);
    if (!node) continue;
    var range = document.createRange();
    var lastTop = null, count = 0;
    for (var ci = 0; ci < node.nodeValue.length; ci++) {
      if (/\s/.test(node.nodeValue[ci])) continue;
      range.setStart(node, ci);
      range.setEnd(node, ci + 1);
      var rr = range.getBoundingClientRect();
      if (lastTop === null || Math.abs(rr.top - lastTop) > 1) {
        if (count) lineSamples.push(count);
        count = 1;
        lastTop = rr.top;
      } else {
        count += 1;
      }
    }
    if (count > 10) lineSamples.push(count);
  }
  lineSamples.sort(function (a, b) { return a - b; });
  out.line_length = lineSamples.length
    ? lineSamples[Math.floor(lineSamples.length / 2)] : null;
  var toc = document.querySelector(".toc");
  if (toc && toc.closest("[data-report-page]")) {
    out.contents = {page: parseInt(
      toc.closest("[data-report-page]").getAttribute("data-report-page"), 10)};
  } else {
    out.contents = {page: null};
  }
  Array.prototype.forEach.call(document.querySelectorAll("section.slide"), function (s, i) {
    var r = rect(s);
    var bottom = r.y;
    for (var k = 0; k < s.children.length; k++) {
      var el = s.children[k];
      if (isChrome(el)) continue;
      var kr = el.getBoundingClientRect();
      if (kr.height > 0 && kr.bottom > bottom) bottom = kr.bottom;
    }
    out.slides.push({
      number: parseInt(s.getAttribute("data-slide") || String(i + 1), 10),
      w: r.w, h: r.h, ratio: r.h > 0 ? r.w / r.h : null,
      content_bottom: bottom - r.y,
      overflow: bottom > r.bottom + 1
    });
  });
  Array.prototype.forEach.call(document.querySelectorAll("img[src]"), function (img) {
    if (!/^data:image\//i.test(img.getAttribute("src") || "")) {
      out.external.push("img " + (img.getAttribute("src") || "").slice(0, 80));
    }
  });
  Array.prototype.forEach.call(document.querySelectorAll("script[src], link[href]"), function (el) {
    var v = el.getAttribute("src") || el.getAttribute("href") || "";
    if (/^https?:/i.test(v)) out.external.push(el.tagName.toLowerCase() + " " + v.slice(0, 80));
  });
  out.offline = {external_resources: out.external};
  var pre = document.createElement("pre");
  pre.id = "agentii-measure-output";
  pre.textContent = JSON.stringify(out);
  document.body.appendChild(pre);
})();
</script>
"""


def _artifact_path(thesis: Path, artifact: str) -> Path:
    name = "thesis-report.html" if artifact == "report" else "deck-report.html"
    return Path(thesis) / name


def _inject(html_text: str) -> str:
    if "</body>" not in html_text:
        raise MeasureError(2, "assembled HTML has no </body> — not a deliverable")
    return html_text.replace("</body>", _MEASURE_SCRIPT + "\n</body>", 1)


def _run_chrome(html_text: str, artifact: str) -> dict:
    chrome = render_report.chrome_bin()
    if not chrome.is_file():
        raise MeasureError(3, f"Google Chrome not found at {chrome} — set CHROME_BIN. "
                             f"Measurement is unavailable; use the `approximate` "
                             f"overflow fallback.")
    tmp = Path(tempfile.mkdtemp(prefix="agentii-measure-"))
    page = tmp / "measure.html"
    page.write_text(_inject(html_text), encoding="utf-8")
    err_log = tmp / "chrome-stderr.log"
    try:
        with open(err_log, "wb") as err_file:
            proc = subprocess.Popen(
                [str(chrome), "--headless=new", "--disable-gpu", "--disable-vsync",
                 "--no-first-run", "--no-default-browser-check",
                 "--virtual-time-budget=10000", "--dump-dom",
                 f"--user-data-dir={tmp / 'profile'}", page.resolve().as_uri()],
                stdout=subprocess.PIPE, stderr=err_file)
        try:
            dom, _ = proc.communicate(timeout=45)
        except subprocess.TimeoutExpired:
            proc.kill()
            try:
                dom, _ = proc.communicate(timeout=10)
            except subprocess.TimeoutExpired:
                dom = b""
            if not dom:
                # The measurement script appends a <pre> to the live DOM only;
                # the source file cannot stand in for it. Report the timeout.
                raise MeasureError(2, "Chrome measurement timed out")
        text = dom.decode("utf-8", "replace") if dom else ""
        m = re.search(r'<pre id="agentii-measure-output">(.*?)</pre>', text, re.S)
        if not m:
            tail = err_log.read_text(encoding="utf-8", errors="replace")[-400:] \
                if err_log.is_file() else ""
            raise MeasureError(2, f"Chrome measurement produced no output: {tail}")
        result = json.loads(_html.unescape(m.group(1)))
        result["artifact"] = artifact
        result["method"] = "chrome-measured"
        result["problems"] = _problems(result)
        return result
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def measure_html(html_text: str, artifact: str = "report") -> dict:
    """Measure an assembled deliverable held in memory (used by assemble)."""
    return _run_chrome(html_text, artifact)


def measure(thesis: Path, artifact: str = "report") -> dict:
    path = _artifact_path(thesis, artifact)
    if not path.is_file():
        raise MeasureError(1, f"{path.name} not found — run assemble first")
    return _run_chrome(path.read_text(encoding="utf-8"), artifact)


def _problems(result: dict) -> list[str]:
    problems: list[str] = []
    if result.get("artifact") == "deck" and not result.get("slides"):
        problems.append("the assembled deck has no slides")
    if result.get("artifact") == "report" and not result.get("pages"):
        problems.append("the assembled report has no pages")
    for page in result.get("pages", []):
        if page.get("overflow"):
            problems.append(
                f"page {page['page']}: content runs past the page bottom "
                f"(measured {page.get('content_bottom', 0):.0f}px of "
                f"{page.get('height', 0):.0f}px)")
    body_pages = [p for p in result.get("pages", []) if p.get("chapter")]
    if body_pages:
        outside = [p for p in body_pages
                   if not PAGE_FILL_MIN <= p.get("fill", 0) <= PAGE_FILL_MAX]
        if outside and len(outside) / len(body_pages) > DENSITY_TOLERATED_SHARE:
            names = ", ".join(f"page {p['page']} ({p['fill']:.0%})" for p in outside)
            problems.append(
                f"{len(outside)} of {len(body_pages)} body pages sit outside the "
                f"65–92% fill band: {names}. Merge, enrich or split each page.")
    if result.get("artifact") == "report":
        pages = result.get("pages", [])
        contents = (result.get("contents") or {}).get("page")
        if len(pages) >= 8 and contents != 2:
            problems.append(f"a report of {len(pages)} pages must carry contents on "
                            f"page 2 (found {contents!r}) (FR-017)")
        measure = result.get("line_length")
        if measure is not None and not 60 <= measure <= 80:
            problems.append(f"body prose measures {measure} characters per line; "
                            f"FR-043 requires 60–80")
    cover = result.get("cover")
    if result.get("artifact") == "report" and cover is None:
        problems.append("the assembled report has no cover page (.cover)")
    if cover:
        missing = [z for z in cover.get("missing", []) if z != "cover-pin"]
        if missing:
            problems.append("cover is missing required zones: "
                            + ", ".join(missing))
        if cover.get("empty"):
            problems.append("cover zones are present but empty: "
                            + ", ".join(cover["empty"]))
        if cover.get("ratio") is None:
            problems.append("cover has no two-column grid (.cover-left/.cover-right)")
        elif abs(cover["ratio"] - GOLDEN) > GOLDEN_TOL:
            problems.append(
                f"cover column ratio is {cover['ratio']:.3f}; the golden-ratio "
                f"contract is {GOLDEN} ± {GOLDEN_TOL}")
        share = cover.get("left_share")
        if share is not None and abs(share - 0.618) > 0.02:
            problems.append(
                f"cover left column is {share:.1%} of the content box; FR-010 "
                f"requires 61.8% ± 2 points")
        if not cover.get("right_fits"):
            problems.append("cover right rail is taller than the cover")
        if cover.get("motif"):
            problems.append("cover carries a decorative motif; the design is "
                            "typographic only (FR-014)")
    for slide in result.get("slides", []):
        if slide.get("ratio") is None or abs(slide["ratio"] - 16 / 9) > 0.01:
            problems.append(f"slide {slide.get('number')} is not 16:9 "
                            f"(ratio {slide.get('ratio')})")
        if slide.get("overflow"):
            problems.append(f"slide {slide.get('number')}: content runs past the "
                            f"slide bottom")
    if result.get("external"):
        problems.append("deliverable references external resources: "
                        + "; ".join(result["external"][:5]))
    return problems


def main(argv: list[str] | None = None) -> int:
    import argparse
    p = argparse.ArgumentParser(prog="measure_report.py", description=__doc__)
    p.add_argument("--thesis", required=True)
    p.add_argument("--artifact", default="report", choices=("report", "deck"))
    args = p.parse_args(argv)
    try:
        result = measure(Path(args.thesis), args.artifact)
    except MeasureError as exc:
        print(exc, file=__import__("sys").stderr)
        return exc.code
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 1 if result["problems"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
