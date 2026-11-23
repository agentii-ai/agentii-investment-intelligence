"""LibreOffice headless render for visual QC (FR-073, FR-105)."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from .paths import RecalcError, UsageError

SOFFICE_CANDIDATES = (
    "/Applications/LibreOffice.app/Contents/MacOS/soffice",
    "/opt/libreoffice/program/soffice",
)


def _soffice() -> str:
    found = shutil.which("soffice")
    if found:
        return found
    for candidate in SOFFICE_CANDIDATES:
        if Path(candidate).is_file():
            return candidate
    return ""


def render_artifact(path: str | Path, *, format: str = "pdf", out_dir: str | Path) -> dict:
    if format not in {"pdf", "png"}:
        raise UsageError(f"unsupported render format: {format}")
    path = Path(path)
    if not path.is_file():
        raise UsageError(f"artifact not found: {path}")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    soffice = _soffice()
    if not soffice:
        return {"ok": False, "status": "unavailable", "reason": "LibreOffice not installed", "pdf": None, "pngs": []}
    pdf_path = out / (path.stem + ".pdf")
    with tempfile.TemporaryDirectory(prefix="render-profile-") as profile:
        command = [
            soffice,
            "--headless",
            "--norestore",
            f"-env:UserInstallation=file://{profile}",
            "--convert-to",
            "pdf",
            "--outdir",
            str(out),
            str(path.resolve()),
        ]
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=180)
        except subprocess.TimeoutExpired as exc:
            raise RecalcError("LibreOffice render timed out") from exc
    if not pdf_path.is_file():
        return {
            "ok": False,
            "status": "failed",
            "reason": (result.stderr or result.stdout or "no PDF produced")[-400:],
            "pdf": None,
            "pngs": [],
        }
    if format == "pdf":
        return {"ok": True, "status": "rendered", "pdf": str(pdf_path), "pngs": []}
    pdftoppm = shutil.which("pdftoppm")
    if not pdftoppm:
        return {"ok": False, "status": "failed", "reason": "pdftoppm not installed", "pdf": str(pdf_path), "pngs": []}
    prefix = out / path.stem
    subprocess.run([pdftoppm, "-png", "-r", "110", str(pdf_path), str(prefix)], capture_output=True, text=True, timeout=180)
    pngs = sorted(str(item) for item in out.glob(path.stem + "-*.png"))
    if not pngs:
        pngs = sorted(str(item) for item in out.glob(path.stem + "*.png"))
    if not pngs:
        return {"ok": False, "status": "failed", "reason": "no PNG produced", "pdf": str(pdf_path), "pngs": []}
    return {"ok": True, "status": "rendered", "pdf": str(pdf_path), "pngs": pngs}


def persist_render(run_render_dir: str | Path, out_path: str | Path, render_result: dict) -> dict:
    """Move render evidence beside the artifact and rewrite its recorded paths."""
    out = Path(out_path)
    destination = out.parent / f"{out.stem}-render"
    if destination.is_file():
        destination.unlink()
    elif destination.is_dir():
        shutil.rmtree(destination, ignore_errors=True)
    persisted = dict(render_result)
    source = Path(run_render_dir)
    if source.is_dir():
        shutil.move(str(source), str(destination))
        pdf = persisted.get("pdf")
        persisted["pdf"] = str(destination / Path(pdf).name) if pdf else None
        persisted["pngs"] = [str(destination / Path(png).name) for png in persisted.get("pngs") or []]
    return persisted
