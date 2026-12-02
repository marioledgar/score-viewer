import logging
import os
from pathlib import Path
from typing import Optional

try:
    import pymupdf
except ImportError:
    try:
        import fitz as pymupdf
    except ImportError:
        pymupdf = None

from .config import THUMBNAIL_FILENAME, THUMBNAIL_WIDTH

logger = logging.getLogger(__name__)

def generate_thumbnail(pdf_path: Path, output_path: Path, width: int = THUMBNAIL_WIDTH) -> bool:
    """
    Generates a thumbnail image from the first page of a PDF using PyMuPDF.
    """
    if not pymupdf:
        logger.warning("PyMuPDF is not installed. Cannot generate thumbnail.")
        return False

    try:
        doc = pymupdf.open(str(pdf_path))
        if len(doc) == 0:
            logger.warning(f"PDF {pdf_path} has no pages.")
            return False

        page = doc.load_page(0)
        
        # Calculate zoom factor to achieve desired width
        # PyMuPDF default resolution is 72 DPI
        rect = page.rect
        if rect.width > 0:
            zoom = width / rect.width
        else:
            zoom = 1.0

        mat = pymupdf.Matrix(zoom, zoom)
        pix = page.get_pixmap(matrix=mat, alpha=False)
        
        pix.save(str(output_path))
        doc.close()
        return True
    except Exception as e:
        logger.error(f"Failed to generate thumbnail for {pdf_path}: {e}")
        return False

def ensure_thumbnail(score_folder: Path) -> Optional[str]:
    """
    Ensures a thumbnail exists for the score folder. 
    If missing or older than the PDF, it generates a new one.
    Returns the thumbnail filename if it exists/was created, else None.
    """
    thumbnail_path = score_folder / THUMBNAIL_FILENAME
    
    # Find the first PDF in the folder
    pdfs = list(score_folder.glob("*.pdf"))
    if not pdfs:
        # No PDFs, can't generate a thumbnail from them
        return None
    
    first_pdf = pdfs[0]
    
    # Check if thumbnail exists and is up to date
    if thumbnail_path.exists():
        thumb_mtime = thumbnail_path.stat().st_mtime
        pdf_mtime = first_pdf.stat().st_mtime
        if thumb_mtime >= pdf_mtime:
            return THUMBNAIL_FILENAME

    # Generate or regenerate
    logger.info(f"Generating thumbnail for {score_folder}")
    if generate_thumbnail(first_pdf, thumbnail_path):
        return THUMBNAIL_FILENAME
        
    return None
