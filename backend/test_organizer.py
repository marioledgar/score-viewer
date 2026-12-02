import tempfile
import unittest
from pathlib import Path

from backend.organizer import (
    to_snake_case,
    build_score_filename,
    rename_score_files,
    unique_file_path,
)


class TestOrganizerFilenameGeneration(unittest.TestCase):
    def test_to_snake_case(self):
        self.assertEqual(to_snake_case("Claude Debussy"), "claude_debussy")
        self.assertEqual(to_snake_case("Clair de Lune"), "clair_de_lune")
        self.assertEqual(to_snake_case("Ph. Rougeron"), "ph_rougeron")
        self.assertEqual(to_snake_case("W. Hurlstone"), "w_hurlstone")
        self.assertEqual(to_snake_case("Fagot (con anotaciones)"), "fagot_con_anotaciones")
        self.assertEqual(to_snake_case("Breitkopf und Härtel"), "breitkopf_und_härtel")
        self.assertEqual(to_snake_case("   Multiple   Spaces   "), "multiple_spaces")
        self.assertEqual(to_snake_case(""), "")
        self.assertEqual(to_snake_case(None), "")

    def test_build_score_filename_no_spaces(self):
        file_info = {
            "label": "Full Score",
            "edition": "Henle Verlag",
            "movement": "Mvt 1"
        }
        filename = build_score_filename(
            composer="Wolfgang Amadeus Mozart",
            title="Concierto de fagot en Si b mayor",
            file_info=file_info,
            original_filename="original file with spaces.pdf"
        )
        self.assertNotIn(" ", filename)
        self.assertEqual(
            filename,
            "wolfgang_amadeus_mozart--concierto_de_fagot_en_si_b_mayor-(full_score-henle_verlag-mvt_1).pdf"
        )

    def test_build_score_filename_without_descriptors(self):
        filename = build_score_filename(
            composer="S. Adler",
            title="Bassoonery",
            file_info={},
            original_filename="anything.pdf"
        )
        self.assertNotIn(" ", filename)
        self.assertEqual(filename, "s_adler--bassoonery.pdf")

    def test_build_score_filename_with_none_or_empty(self):
        filename = build_score_filename(
            composer=None,
            title="",
            file_info={},
            original_filename="track.mp3"
        )
        self.assertNotIn(" ", filename)
        self.assertEqual(filename, "unknown_composer--untitled.mp3")

    def test_rename_score_files_removes_spaces(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            folder = Path(tmpdir)
            old_name = "Wolfgang Amadeus Mozart--Concierto de fagot en Si b mayor-(Full Score).pdf"
            old_path = folder / old_name
            old_path.write_bytes(b"%PDF-1.4\n%EOF")

            files_meta = [{
                "name": old_name,
                "label": "Full Score",
                "edition": None,
                "movement": None
            }]

            renamed = rename_score_files(
                folder,
                composer="Wolfgang Amadeus Mozart",
                title="Concierto de fagot en Si b mayor",
                files=files_meta
            )

            self.assertEqual(len(renamed), 1)
            new_name = renamed[0]["name"]
            self.assertNotIn(" ", new_name)
            self.assertEqual(
                new_name,
                "wolfgang_amadeus_mozart--concierto_de_fagot_en_si_b_mayor-(full_score).pdf"
            )
            self.assertTrue((folder / new_name).exists())
            self.assertFalse(old_path.exists())


if __name__ == "__main__":
    unittest.main()
