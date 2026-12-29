"""Stage 3/4/6: Local LaTeX-to-PDF compiler with strict pypdf 1-page gate.

Prefers `tectonic` (PATH or %LOCALAPPDATA%\\tectonic\\tectonic.exe), falls back to
`pdflatex`. Uses pypdf.PdfReader to count exact pages; if pages != 1, returns
(None, "PAGE_OVERFLOW ...") so prepare.py never promotes it to READY_TO_SEND.
"""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
from typing import Optional, Tuple

from pypdf import PdfReader


MIN_VALID_PDF_BYTES = 5120
INSTALL_HINT = (
    "No local LaTeX compiler found (tectonic/pdflatex). "
    "Install with: winget install tectonic-typesetting.tectonic"
)


def detect_compiler() -> Optional[str]:
    """Return path/command for tectonic, pdflatex, or None."""
    which_tectonic = shutil.which("tectonic")
    if which_tectonic:
        return which_tectonic

    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if local_app_data:
        local_tectonic = Path(local_app_data) / "tectonic" / "tectonic.exe"
        if local_tectonic.exists():
            return str(local_tectonic)

    which_pdflatex = shutil.which("pdflatex")
    if which_pdflatex:
        return which_pdflatex
    return None


def count_pdf_pages(pdf_path: Path) -> int:
    """Return exact page count via pypdf.PdfReader."""
    if not pdf_path.exists():
        return 0
    reader = PdfReader(str(pdf_path))
    return len(reader.pages)


def compile_tex_to_pdf(tex_path: Path, timeout: int = 90) -> Tuple[Optional[Path], str]:
    """Compile a single .tex file to .pdf and strictly enforce pages == 1.

    Returns (pdf_path_if_strictly_1_page, status_message).
    """
    if not tex_path.exists():
        return None, f"TeX file not found: {tex_path}"

    compiler = detect_compiler()
    if not compiler:
        return None, INSTALL_HINT

    out_dir = tex_path.parent
    pdf_path = out_dir / f"{tex_path.stem}.pdf"

    try:
        compiler_name = Path(compiler).stem.lower()
        if compiler_name == "tectonic":
            cmd = [compiler, "--outdir", str(out_dir), str(tex_path)]
        else:
            cmd = [
                compiler,
                "-interaction=nonstopmode",
                "-halt-on-error",
                "-output-directory",
                str(out_dir),
                str(tex_path),
            ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)

        if proc.returncode != 0:
            err_tail = (proc.stderr or proc.stdout or "").strip()[-400:]
            return None, f"{compiler_name} failed (code {proc.returncode}): {err_tail}"

        if not pdf_path.exists():
            return None, f"{compiler_name} completed but PDF was not created: {pdf_path}"

        size = pdf_path.stat().st_size
        if size <= MIN_VALID_PDF_BYTES:
            return None, f"PDF too small ({size} bytes <= {MIN_VALID_PDF_BYTES}): {pdf_path}"

        pages = count_pdf_pages(pdf_path)
        if pages != 1:
            return None, f"PAGE_OVERFLOW ({pages} pages, {size} bytes) via {compiler_name}"
        return pdf_path, f"OK 1-page PDF ({pages} page, {size} bytes) via {compiler_name}"
    except subprocess.TimeoutExpired:
        return None, f"{compiler} timed out after {timeout}s for {tex_path.name}"
    except Exception as exc:
        return None, f"Compiler error: {exc}"


def compile_all_tailored(resumes_dir: Path) -> Tuple[int, int, int, str]:
    """Compile every .tex in resumes_dir. Returns (one_page_ok, overflow_count, fail_count, note)."""
    compiler = detect_compiler()
    if not compiler:
        return 0, 0, 0, INSTALL_HINT

    ok = 0
    overflow = 0
    failed = 0
    for tex_path in sorted(resumes_dir.glob("*.tex")):
        pdf_path, msg = compile_tex_to_pdf(tex_path)
        if pdf_path:
            ok += 1
        elif "PAGE_OVERFLOW" in msg:
            overflow += 1
        else:
            failed += 1
    return ok, overflow, failed, f"Using {compiler}"


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        comp = detect_compiler()
        print(f"Detected compiler: {comp or 'NONE'}")
        if not comp:
            print(INSTALL_HINT)
        raise SystemExit(0)

    target = Path(sys.argv[1])
    pdf, msg = compile_tex_to_pdf(target)
    print(f"[{'OK' if pdf else 'FAIL'}] {msg}")
    if pdf:
        print(f"PDF: {pdf}")
