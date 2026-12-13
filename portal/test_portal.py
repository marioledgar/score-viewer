import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from portal.score_bridge import (
    ScoreBridge,
    allowed_extensions_from_options,
    prepare_file_uri,
    should_offer_score_picker,
)


class PortalBridgeTests(unittest.TestCase):
    def test_should_offer_score_picker_respects_directory_and_filters(self):
        # Empty options -> offer score picker
        self.assertTrue(should_offer_score_picker({}))

        # Directory picker -> bypass straight to GNOME Files
        self.assertFalse(should_offer_score_picker({"directory": True}))

        # Image-only upload (e.g. WhatsApp photo upload) -> bypass
        img_opts = {
            "filters": [
                ("Images", [(1, "image/png"), (1, "image/jpeg"), (0, "*.webp")]),
            ]
        }
        self.assertFalse(should_offer_score_picker(img_opts))

        # Video-only upload -> bypass
        vid_opts = {"filters": [("Videos", [(1, "video/*")])]}
        self.assertFalse(should_offer_score_picker(vid_opts))

        # PDF filter -> offer score picker and narrow allowed extensions to .pdf
        pdf_opts = {"filters": [("PDF Documents", [(0, "*.pdf"), (1, "application/pdf")])]}
        self.assertTrue(should_offer_score_picker(pdf_opts))
        self.assertEqual(allowed_extensions_from_options(pdf_opts), {".pdf"})

        # Mixed PDF + All Files -> offer score picker, no extension restriction
        all_opts = {
            "filters": [
                ("PDF", [(0, "*.pdf")]),
                ("All Files", [(0, "*")]),
            ]
        }
        self.assertTrue(should_offer_score_picker(all_opts))
        self.assertIsNone(allowed_extensions_from_options(all_opts))

        # Audio filter -> offer score picker
        audio_opts = {"filters": [("Audio", [(1, "audio/*")])]}
        self.assertTrue(should_offer_score_picker(audio_opts))
        allowed_audio = allowed_extensions_from_options(audio_opts)
        self.assertIsNotNone(allowed_audio)
        self.assertIn(".mp3", allowed_audio)
        self.assertNotIn(".pdf", allowed_audio)

    def test_score_bridge_offline_scan_and_search(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            mozart_dir = base / "Mozart" / "Concerto K. 191"
            mozart_dir.mkdir(parents=True)
            (mozart_dir / "Full Score.pdf").write_bytes(b"%PDF-1.4\n")
            (mozart_dir / "Bassoon.mp3").write_bytes(b"ID3")
            (mozart_dir / "metadata.json").write_text(
                '{"title": "Concerto in Bb", "composer": "Wolfgang Amadeus Mozart", '
                '"instrumentation": {"category": "accompanied", "instruments": ["Bassoon", "Piano"]}}',
                encoding="utf-8",
            )

            bach_dir = base / "Bach" / "Partita"
            bach_dir.mkdir(parents=True)
            (bach_dir / "Flute.pdf").write_bytes(b"%PDF-1.4\n")

            bridge = ScoreBridge(scores_base_path=base, server_url="http://127.0.0.1:1")
            all_scores = bridge.search()
            self.assertEqual(len(all_scores), 2)

            mozart_pdf = bridge.search(query="composer:Mozart bassoon", pdf_only=True)
            self.assertEqual(len(mozart_pdf), 1)
            self.assertEqual(mozart_pdf[0]["title"], "Concerto in Bb")
            self.assertEqual([f["name"] for f in mozart_pdf[0]["files"]], ["Full Score.pdf"])

    def test_prepare_file_uri_uncompressed_and_compressed_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            small_pdf = tmp_path / "Small.pdf"
            small_pdf.write_bytes(b"%PDF-1.4\n" + b"0" * 100)
            self.assertEqual(prepare_file_uri(small_pdf, compress_pdf=True), small_pdf.resolve().as_uri())

            large_pdf = tmp_path / "LargeScore.pdf"
            large_pdf.write_bytes(b"%PDF-1.4\n" + b"A" * 1_700_000)
            mock_cache = tmp_path / "cache"

            with patch("portal.score_bridge.PICKER_TMP_DIR", mock_cache), patch(
                "portal.score_bridge._compress_pdf_bytes", return_value=b"%PDF-1.4\ncompressed"
            ):
                uri = prepare_file_uri(large_pdf, compress_pdf=True)
                self.assertTrue(uri.startswith("file://"))
                self.assertTrue(uri.endswith("/LargeScore.pdf"))
                self.assertIn("cache", uri)
                # Original file must remain untouched
                self.assertEqual(large_pdf.stat().st_size, 1_700_009)


if __name__ == "__main__":
    unittest.main()
