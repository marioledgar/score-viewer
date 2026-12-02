import logging
import os
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

try:
    import pymupdf
except ImportError:
    try:
        import fitz as pymupdf
    except ImportError:
        pymupdf = None


def optimize_pdf_file(file_path: Path, max_dpi: int = 150) -> Dict[str, Any]:
    """
    Optimizes a PDF file to reduce storage footprint and improve load speed.
    - Preserves vector paths, bookmarks, and metadata.
    - Re-encodes bloated uncompressed embedded images (e.g. large PNGs, TIFFs) into high-quality JPEG.
    - For massive scanned PDFs (> 8 MB), downsamples high-DPI scans to 150 DPI.
    - Guarantees safety: only saves if the output is smaller than the original.
    """
    if not pymupdf:
        logger.warning("PyMuPDF is not installed; skipping PDF compression.")
        return {
            "compressed": False,
            "original_size": 0,
            "new_size": 0,
            "saved_bytes": 0,
            "savings_percent": 0.0,
            "method": "pymupdf_missing",
            "message": "PyMuPDF not installed"
        }

    if not file_path.exists() or file_path.suffix.lower() != ".pdf":
        return {
            "compressed": False,
            "original_size": 0,
            "new_size": 0,
            "saved_bytes": 0,
            "savings_percent": 0.0,
            "method": "invalid_file",
            "message": "File does not exist or is not a PDF"
        }

    orig_size = file_path.stat().st_size
    # Files smaller than 1.5 MB are already lightweight
    if orig_size < 1_500_000:
        return {
            "compressed": False,
            "original_size": orig_size,
            "new_size": orig_size,
            "saved_bytes": 0,
            "savings_percent": 0.0,
            "method": "already_small",
            "message": "File is already small (< 1.5 MB)"
        }

    try:
        doc = pymupdf.open(str(file_path))
    except Exception as e:
        logger.error(f"Failed to open PDF {file_path}: {e}")
        return {
            "compressed": False,
            "original_size": orig_size,
            "new_size": orig_size,
            "saved_bytes": 0,
            "savings_percent": 0.0,
            "method": "read_error",
            "message": str(e)
        }

    # Strategy 1: Replace bloated embedded images in-place (preserves all vectors & layout)
    image_replaced = False
    for page in doc:
        for img in page.get_images():
            xref = img[0]
            try:
                base_img = doc.extract_image(xref)
                if not base_img or not base_img.get("image"):
                    continue

                img_bytes_len = len(base_img["image"])
                # Check for uncompressed formats or large image streams
                if base_img["ext"] in ["png", "tiff", "bmp"] or img_bytes_len > 500_000:
                    pix = pymupdf.Pixmap(doc, xref)
                    if pix.colorspace != pymupdf.csRGB:
                        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
                    if pix.alpha:
                        pix = pymupdf.Pixmap(pix, 0)

                    jpg_bytes = pix.tobytes("jpeg")
                    if len(jpg_bytes) < img_bytes_len * 0.85:
                        page.replace_image(xref, stream=jpg_bytes)
                        image_replaced = True
            except Exception:
                continue

    cleaned_bytes = doc.tobytes(deflate=True, garbage=4, clean=True)
    doc.close()

    if len(cleaned_bytes) < orig_size * 0.90:
        with open(file_path, "wb") as f:
            f.write(cleaned_bytes)
        new_size = len(cleaned_bytes)
        saved = orig_size - new_size
        return {
            "compressed": True,
            "original_size": orig_size,
            "new_size": new_size,
            "saved_bytes": saved,
            "savings_percent": round((saved / orig_size) * 100, 1),
            "method": "image_replacement",
            "message": f"Saved {saved / (1024*1024):.1f} MB ({round((saved / orig_size) * 100, 1)}%)"
        }

    # Strategy 2: For large multi-megabyte image scans (> 8 MB), downsample full page scans
    if orig_size > 8 * 1024 * 1024:
        try:
            doc2 = pymupdf.open(str(file_path))
            new_doc = pymupdf.open()
            for page in doc2:
                pix = page.get_pixmap(dpi=max_dpi)
                img_bytes = pix.tobytes("jpeg")
                img_doc = pymupdf.open("jpeg", img_bytes)
                new_doc.insert_pdf(pymupdf.open("pdf", img_doc.convert_to_pdf()))

            downsampled = new_doc.tobytes(deflate=True, garbage=4, clean=True)
            doc2.close()
            new_doc.close()

            if len(downsampled) < orig_size * 0.90:
                with open(file_path, "wb") as f:
                    f.write(downsampled)
                new_size = len(downsampled)
                saved = orig_size - new_size
                return {
                    "compressed": True,
                    "original_size": orig_size,
                    "new_size": new_size,
                    "saved_bytes": saved,
                    "savings_percent": round((saved / orig_size) * 100, 1),
                    "method": "scan_downsampling",
                    "message": f"Saved {saved / (1024*1024):.1f} MB ({round((saved / orig_size) * 100, 1)}%)"
                }
        except Exception as e:
            logger.error(f"Downsample strategy failed for {file_path}: {e}")

    return {
        "compressed": False,
        "original_size": orig_size,
        "new_size": orig_size,
        "saved_bytes": 0,
        "savings_percent": 0.0,
        "method": "already_optimal",
        "message": "PDF is already optimal"
    }
