import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf
from fastapi import HTTPException
from starlette.datastructures import UploadFile

from backend.config import SCORES_BASE_PATH
from backend.compressor import optimize_pdf_file
from backend.scanner import get_md5_hash
from backend.main import compress_score_file, create_score, cache


class TestCompressor(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.test_dir = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _create_small_pdf(self, path: Path):
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((50, 50), "Hello small PDF")
        doc.save(str(path))
        doc.close()

    def _create_bloated_pdf(self, path: Path):
        doc = pymupdf.open()
        page = doc.new_page(width=600, height=800)
        # Create uncompressed pixmap RGB
        pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 1000, 1000), 1)
        page.insert_image(pymupdf.Rect(50, 50, 550, 750), stream=pix.tobytes("png"))
        doc.save(str(path))
        doc.close()

    def test_invalid_file(self):
        # Non-existent file
        non_existent = self.test_dir / "does_not_exist.pdf"
        res = optimize_pdf_file(non_existent)
        self.assertFalse(res["compressed"])
        self.assertEqual(res["method"], "invalid_file")

        # Non-PDF file
        txt_file = self.test_dir / "test.txt"
        txt_file.write_text("not a pdf")
        res2 = optimize_pdf_file(txt_file)
        self.assertFalse(res2["compressed"])
        self.assertEqual(res2["method"], "invalid_file")

    def test_small_pdf_skipped(self):
        small_pdf = self.test_dir / "small.pdf"
        self._create_small_pdf(small_pdf)
        orig_size = small_pdf.stat().st_size
        self.assertLess(orig_size, 1_500_000)

        res = optimize_pdf_file(small_pdf)
        self.assertFalse(res["compressed"])
        self.assertEqual(res["method"], "already_small")
        self.assertEqual(small_pdf.stat().st_size, orig_size)

    def test_bloated_pdf_compressed(self):
        bloated_pdf = self.test_dir / "bloated.pdf"
        self._create_bloated_pdf(bloated_pdf)
        orig_size = bloated_pdf.stat().st_size
        self.assertGreater(orig_size, 2_000_000)

        res = optimize_pdf_file(bloated_pdf)
        self.assertTrue(res["compressed"])
        self.assertEqual(res["method"], "image_replacement")
        self.assertGreater(res["savings_percent"], 40.0)
        self.assertLess(bloated_pdf.stat().st_size, orig_size)

    def test_already_optimal_pdf(self):
        # Create a PDF > 1.5 MB with already compressed JPEG images
        test_pdf = self.test_dir / "already_optimal.pdf"
        doc = pymupdf.open()
        for _ in range(10):
            rand_bytes = os.urandom(400 * 400 * 3)
            pix = pymupdf.Pixmap(pymupdf.csRGB, 400, 400, rand_bytes, False)
            jpg = pix.tobytes("jpeg", 80)
            p = doc.new_page(width=600, height=800)
            p.insert_image(pymupdf.Rect(50, 50, 550, 750), stream=jpg)
        doc.save(str(test_pdf), deflate=True)
        doc.close()

        orig_size = test_pdf.stat().st_size
        self.assertGreater(orig_size, 1_500_000)

        res = optimize_pdf_file(test_pdf)
        self.assertFalse(res["compressed"])
        self.assertEqual(res["method"], "already_optimal")
        self.assertEqual(test_pdf.stat().st_size, orig_size)


class TestCompressorEndpoint(unittest.TestCase):
    def setUp(self):
        # Create a mock score folder in SCORES_BASE_PATH
        self.score_folder_name = "_test_compress_score"
        self.score_dir = SCORES_BASE_PATH / self.score_folder_name
        self.score_dir.mkdir(parents=True, exist_ok=True)

        self.mock_score_id = get_md5_hash(self.score_folder_name)
        self.test_pdf_name = "test_score.pdf"
        self.test_pdf_path = self.score_dir / self.test_pdf_name

        # Create bloated PDF
        doc = pymupdf.open()
        page = doc.new_page(width=600, height=800)
        pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 1000, 1000), 1)
        page.insert_image(pymupdf.Rect(50, 50, 550, 750), stream=pix.tobytes("png"))
        doc.save(str(self.test_pdf_path))
        doc.close()

        # Non-pdf file for validation tests
        self.test_txt_path = self.score_dir / "notes.txt"
        self.test_txt_path.write_text("some notes")

        # Refresh cache to discover test score
        cache.refresh()

    def tearDown(self):
        if self.score_dir.exists():
            shutil.rmtree(self.score_dir, ignore_errors=True)
        cache.refresh()

    def test_score_not_found(self):
        with self.assertRaises(HTTPException) as ctx:
            compress_score_file("non-existent-id", self.test_pdf_name)
        self.assertEqual(ctx.exception.status_code, 404)

    def test_file_not_found(self):
        with self.assertRaises(HTTPException) as ctx:
            compress_score_file(self.mock_score_id, "ghost.pdf")
        self.assertEqual(ctx.exception.status_code, 404)

    def test_non_pdf_rejected(self):
        with self.assertRaises(HTTPException) as ctx:
            compress_score_file(self.mock_score_id, "notes.txt")
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertIn("Only PDF files", ctx.exception.detail)

    def test_path_traversal_blocked(self):
        with self.assertRaises(HTTPException) as ctx:
            compress_score_file(self.mock_score_id, "../../../etc/passwd")
        self.assertIn(ctx.exception.status_code, [403, 404])

    def test_successful_compression(self):
        orig_size = self.test_pdf_path.stat().st_size
        response = compress_score_file(self.mock_score_id, self.test_pdf_name)
        self.assertTrue(response["success"])
        res = response["result"]
        self.assertTrue(res["compressed"])
        self.assertGreater(orig_size, self.test_pdf_path.stat().st_size)


class TestCreateScoreUploadWithCompression(unittest.IsolatedAsyncioTestCase):
    async def test_create_score_with_compression(self):
        doc = pymupdf.open()
        page = doc.new_page(width=600, height=800)
        pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 1000, 1000), 1)
        page.insert_image(pymupdf.Rect(50, 50, 550, 750), stream=pix.tobytes("png"))
        pdf_bytes = doc.tobytes()
        doc.close()

        upload = UploadFile(filename="bloated.pdf", file=io.BytesIO(pdf_bytes))
        title = "Test Create Score Compressed"
        composer = "Tester"

        res = await create_score(
            title=title,
            composer=composer,
            type=None,
            period=None,
            year=None,
            date=None,
            catalog=None,
            opus=None,
            number_of_movements=None,
            movements=None,
            playlists=None,
            details=None,
            instrumentation_category=None,
            instruments=None,
            file_roles=json.dumps([{"role": "score"}]),
            compress_pdf=True,
            files=[upload],
        )
        folder = SCORES_BASE_PATH / res["folder"]
        saved_file = folder / res["files"][0]["name"]
        try:
            self.assertLess(saved_file.stat().st_size, len(pdf_bytes) * 0.2)
        finally:
            if folder.exists():
                shutil.rmtree(folder, ignore_errors=True)
            cache.refresh()

    async def test_create_score_without_compression(self):
        doc = pymupdf.open()
        page = doc.new_page(width=600, height=800)
        pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 1000, 1000), 1)
        page.insert_image(pymupdf.Rect(50, 50, 550, 750), stream=pix.tobytes("png"))
        pdf_bytes = doc.tobytes()
        doc.close()

        upload = UploadFile(filename="bloated_raw.pdf", file=io.BytesIO(pdf_bytes))
        title = "Test Create Score Uncompressed"
        composer = "Tester"

        res = await create_score(
            title=title,
            composer=composer,
            type=None,
            period=None,
            year=None,
            date=None,
            catalog=None,
            opus=None,
            number_of_movements=None,
            movements=None,
            playlists=None,
            details=None,
            instrumentation_category=None,
            instruments=None,
            file_roles=json.dumps([{"role": "score"}]),
            compress_pdf=False,
            files=[upload],
        )
        folder = SCORES_BASE_PATH / res["folder"]
        saved_file = folder / res["files"][0]["name"]
        try:
            self.assertEqual(saved_file.stat().st_size, len(pdf_bytes))
        finally:
            if folder.exists():
                shutil.rmtree(folder, ignore_errors=True)
            cache.refresh()
