import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from starlette.datastructures import UploadFile

from backend.config import AUDIO_EXTENSIONS, SUPPORTED_EXTENSIONS, SCORE_EXTENSIONS
from backend.scanner import scan_scores, ScoreCache
from backend.organizer import rename_score_files, read_metadata
from backend.main import app, create_score, upload_files, get_file


class TestAudioUpload(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.test_dir = Path(self.temp_dir.name)
        self.scores_dir = self.test_dir / "Scores"
        self.scores_dir.mkdir(parents=True, exist_ok=True)
        self.patcher = patch("backend.main.SCORES_BASE_PATH", self.scores_dir)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        self.temp_dir.cleanup()

    def test_config_audio_extensions(self):
        self.assertIn(".mp3", AUDIO_EXTENSIONS)
        self.assertIn(".wav", AUDIO_EXTENSIONS)
        self.assertIn(".flac", AUDIO_EXTENSIONS)
        self.assertIn(".m4a", AUDIO_EXTENSIONS)
        self.assertIn(".ogg", AUDIO_EXTENSIONS)
        self.assertTrue(AUDIO_EXTENSIONS.issubset(SUPPORTED_EXTENSIONS))
        self.assertTrue(SCORE_EXTENSIONS.issubset(SUPPORTED_EXTENSIONS))

    async def test_create_score_with_audio_upload(self):
        audio_content = b"ID3\x03\x00\x00\x00\x00\x00\x00FakeMP3Data"
        upload = UploadFile(filename="reference.mp3", file=io.BytesIO(audio_content))

        roles = json.dumps([{"role": "audio", "label": "Reference Recording"}])
        with patch("backend.main.cache", ScoreCache(self.scores_dir)):
            score = await create_score(
                title="Clair de Lune",
                composer="Claude Debussy",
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
                file_roles=roles,
                compress_pdf=True,
                files=[upload]
            )

        self.assertIsNotNone(score)
        self.assertEqual(score["title"], "Clair de Lune")
        self.assertEqual(score["composer"], "Claude Debussy")

        score_files = score.get("files", [])
        self.assertEqual(len(score_files), 1)
        audio_entry = score_files[0]
        self.assertEqual(audio_entry["ext"], ".mp3")
        self.assertEqual(audio_entry["role"], "audio")
        self.assertEqual(audio_entry["label"], "Reference Recording")

        # Verify file exists on disk
        saved_file = self.scores_dir / audio_entry["path"]
        self.assertTrue(saved_file.exists())
        self.assertEqual(saved_file.read_bytes(), audio_content)

    async def test_upload_audio_file_to_existing_score(self):
        # First create score with a valid pdf
        import pymupdf
        doc = pymupdf.open()
        doc.new_page()
        pdf_bytes = doc.tobytes()
        doc.close()

        pdf_upload = UploadFile(filename="score.pdf", file=io.BytesIO(pdf_bytes))
        roles = json.dumps([{"role": "score", "label": "Full Score"}])

        cache = ScoreCache(self.scores_dir)
        with patch("backend.main.cache", cache):
            score = await create_score(
                title="Nocturne Op 9 No 2",
                composer="Frederic Chopin",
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
                file_roles=roles,
                compress_pdf=False,
                files=[pdf_upload]
            )
            score_id = score["id"]

            # Now upload an audio file
            wav_content = b"RIFF\x24\x00\x00\x00WAVEfmt FakeWAVData"
            wav_upload = UploadFile(filename="performance.wav", file=io.BytesIO(wav_content))
            audio_roles = json.dumps([{"role": "audio", "label": "Live Performance"}])

            updated_score = await upload_files(
                score_id=score_id,
                file_roles=audio_roles,
                compress_pdf=True,
                files=[wav_upload]
            )

        files = updated_score.get("files", [])
        self.assertEqual(len(files), 2)
        wav_entries = [f for f in files if f["ext"] == ".wav"]
        self.assertEqual(len(wav_entries), 1)
        self.assertEqual(wav_entries[0]["role"], "audio")
        self.assertEqual(wav_entries[0]["label"], "Live Performance")

        # Verify disk file
        wav_disk_path = self.scores_dir / wav_entries[0]["path"]
        self.assertTrue(wav_disk_path.exists())
        self.assertEqual(wav_disk_path.read_bytes(), wav_content)

    def test_audio_file_mime_type_serving(self):
        comp_dir = self.scores_dir / "Debussy" / "La Mer"
        comp_dir.mkdir(parents=True, exist_ok=True)
        audio_file = comp_dir / "audio.mp3"
        audio_file.write_bytes(b"FakeMP3")

        rel_path = "Debussy/La Mer/audio.mp3"
        response = get_file(rel_path)
        self.assertEqual(response.media_type, "audio/mpeg")

        wav_file = comp_dir / "audio.wav"
        wav_file.write_bytes(b"FakeWAV")
        rel_path_wav = "Debussy/La Mer/audio.wav"
        response_wav = get_file(rel_path_wav)
        self.assertIn("audio/", response_wav.media_type)

    def test_scanner_detects_audio_files(self):
        comp_dir = self.scores_dir / "Bach" / "Air"
        comp_dir.mkdir(parents=True, exist_ok=True)
        (comp_dir / "recording.ogg").write_bytes(b"FakeOGG")

        scores = scan_scores(self.scores_dir)
        self.assertEqual(len(scores), 1)
        self.assertEqual(len(scores[0]["files"]), 1)
        file_info = scores[0]["files"][0]
        self.assertEqual(file_info["ext"], ".ogg")
        self.assertEqual(file_info["role"], "audio")


if __name__ == "__main__":
    unittest.main()
