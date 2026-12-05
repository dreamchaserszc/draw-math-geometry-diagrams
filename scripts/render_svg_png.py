#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Standalone SVG -> PNG renderer for draw-math-geometry-diagrams.

Uses PyMuPDF (fitz) + Pillow when available in local Python so rendering works
out-of-the-box on Windows without requiring Codex's internal Node `sharp` path.
"""

from __future__ import annotations

import argparse
import io
import sys
from pathlib import Path


def render_svg_to_png(svg_path: Path, png_path: Path, scale: float = 2.5) -> tuple[int, int]:
    if not svg_path.exists():
        raise FileNotFoundError(f"Input SVG does not exist: {svg_path}")

    try:
        import pymupdf as fitz
    except ImportError:
        try:
            import fitz  # PyMuPDF legacy import
        except ImportError as exc:
            raise RuntimeError(
                "PyMuPDF (pymupdf/fitz) is unavailable in current Python. "
                "Install PyMuPDF (`pip install pymupdf`) or use render_svg_png.js with sharp."
            ) from exc

    png_path.parent.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(str(svg_path))
    try:
        page = doc[0]
        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
        width, height = pix.width, pix.height
        png_bytes = pix.tobytes("png")
    finally:
        doc.close()

    # Ensure opaque white background if source SVG omitted background rect
    try:
        from PIL import Image

        im = Image.open(io.BytesIO(png_bytes))
        if im.mode in ("RGBA", "LA"):
            bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
            im = Image.alpha_composite(bg, im.convert("RGBA")).convert("RGB")
            im.save(str(png_path), format="PNG")
            return im.size
    except ImportError:
        pass

    png_path.write_bytes(png_bytes)
    return width, height


def main() -> int:
    parser = argparse.ArgumentParser(description="Render SVG file to crisp PNG via PyMuPDF.")
    parser.add_argument("input_svg", help="Input SVG path")
    parser.add_argument("output_png", help="Output PNG path")
    parser.add_argument("--scale", type=float, default=2.5, help="Rasterization zoom factor (default: 2.5)")
    args = parser.parse_args()

    try:
        w, h = render_svg_to_png(Path(args.input_svg).resolve(), Path(args.output_png).resolve(), scale=args.scale)
        print(f"WROTE: {Path(args.output_png).resolve()} | {w}x{h} | png")
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
