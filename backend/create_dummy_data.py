import os
import json
from pathlib import Path

# Paths
BASE_DIR = Path(__file__).parent.parent.resolve()
SCORES_DIR = BASE_DIR / "Scores"

dummy_scores = [
    {
        "composer": "Johann Sebastian Bach",
        "title": "Cello Suite No. 1 in G major, BWV 1007",
        "folder": "J.S. Bach/Cello Suite No. 1",
        "metadata": {
            "title": "Cello Suite No. 1 in G major, BWV 1007",
            "composer": "Johann Sebastian Bach",
            "type": "Suite",
            "period": "Baroque",
            "year": "1720",
            "date": "2026-05-30",
            "catalog": "BWV",
            "opus": "1007",
            "number_of_movements": 6,
            "movements": ["Prelude", "Allemande", "Courante", "Sarabande", "Minuets I & II", "Gigue"],
            "instrumentation": {
                "category": "solo",
                "instruments": ["Cello"]
            },
            "playlists": ["practice", "favorites"],
            "details": {}
        },
        "files": [
            {"name": "BWV1007_Cello_Suite_1.pdf", "role": "score", "label": "Full Score"}
        ]
    },
    {
        "composer": "Ludwig van Beethoven",
        "title": "Symphony No. 5 in C minor, Op. 67",
        "folder": "L. van Beethoven/Symphony No. 5",
        "metadata": {
            "title": "Symphony No. 5 in C minor, Op. 67",
            "composer": "Ludwig van Beethoven",
            "type": "Symphony",
            "period": "Classical",
            "year": "1808",
            "date": "2026-05-30",
            "catalog": "Op.",
            "opus": "67",
            "number_of_movements": 4,
            "movements": [
                "I. Allegro con brio",
                "II. Andante con moto",
                "III. Scherzo: Allegro",
                "IV. Allegro"
            ],
            "instrumentation": {
                "category": "orchestra",
                "instruments": ["Orchestra"]
            },
            "playlists": ["concert"],
            "details": {}
        },
        "files": [
            {"name": "Beethoven_Symphony_5_Full_Score.pdf", "role": "score", "label": "Full Orchestral Score"},
            {"name": "Beethoven_Symphony_5_Violin_I.pdf", "role": "part", "label": "Violin I part"}
        ]
    },
    {
        "composer": "Frédéric Chopin",
        "title": "Nocturne in E-flat major, Op. 9, No. 2",
        "folder": "F. Chopin/Nocturne Op. 9 No. 2",
        "metadata": {
            "title": "Nocturne in E-flat major, Op. 9, No. 2",
            "composer": "Frédéric Chopin",
            "type": "Nocturne",
            "period": "Romantic",
            "year": "1832",
            "date": "2026-05-30",
            "catalog": "Op.",
            "opus": "9 No. 2",
            "number_of_movements": 1,
            "movements": ["Andante"],
            "instrumentation": {
                "category": "solo",
                "instruments": ["Piano"]
            },
            "playlists": ["favorites"],
            "details": {}
        },
        "files": [
            {"name": "Chopin_Nocturne_Op9_No2.pdf", "role": "score", "label": "Urtext Edition"}
        ]
    },
    {
        "composer": "Wolfgang Amadeus Mozart",
        "title": "Clarinet Concerto in A major, K. 622",
        "folder": "W.A. Mozart/Clarinet Concerto",
        "metadata": {
            "title": "Clarinet Concerto in A major, K. 622",
            "composer": "Wolfgang Amadeus Mozart",
            "type": "Concerto",
            "period": "Classical",
            "year": "1791",
            "date": "2026-05-30",
            "catalog": "K.",
            "opus": "622",
            "number_of_movements": 3,
            "movements": ["I. Allegro", "II. Adagio", "III. Rondo: Allegro"],
            "instrumentation": {
                "category": "accompanied",
                "instruments": ["Clarinet", "Piano"]
            },
            "playlists": ["practice"],
            "details": {}
        },
        "files": [
            {"name": "Mozart_Clarinet_Concerto_K622_Clarinet.pdf", "role": "part", "label": "Clarinet Part (A)"},
            {"name": "Mozart_Clarinet_Concerto_K622_Piano.pdf", "role": "score", "label": "Piano Reduction"}
        ]
    },
    {
        "composer": "Claude Debussy",
        "title": "Clair de Lune",
        "folder": "Claude Debussy/Clair de Lune",
        "metadata": {
            "title": "Clair de Lune (Suite bergamasque No. 3)",
            "composer": "Claude Debussy",
            "type": "Suite",
            "period": "Impressionist",
            "year": "1905",
            "date": "2026-05-30",
            "catalog": "L.",
            "opus": "75",
            "number_of_movements": 1,
            "movements": ["Andante très expressif"],
            "instrumentation": {
                "category": "solo",
                "instruments": ["Piano"]
            },
            "playlists": ["favorites"],
            "details": {}
        },
        "files": [
            {"name": "Debussy_Clair_de_Lune.pdf", "role": "score", "label": "Original Piano Solo"}
        ]
    }
]

def generate_dummy_data():
    print("Generating dummy score directories...")
    for score in dummy_scores:
        folder_path = SCORES_DIR / score["folder"]
        folder_path.mkdir(parents=True, exist_ok=True)
        
        # Create empty mock PDFs
        files_metadata = []
        for file in score["files"]:
            file_name = file["name"]
            pdf_path = folder_path / file_name
            if not pdf_path.exists():
                with open(pdf_path, "wb") as f:
                    # Write minimal valid 1-page PDF header/footer so it is recognized or at least can be parsed/ignored gracefully
                    f.write(b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] >>\nendobj\nxref\n0 4\n0000000000 65535 f\n0000000009 00000 n\n0000000056 00000 n\n0000000111 00000 n\ntrailer\n<< /Size 4 /Root 1 0 R >>\nstartxref\n178\n%%EOF\n")
            
            # Build files metadata section
            files_metadata.append({
                "name": file_name,
                "ext": ".pdf",
                "path": f"{score['folder']}/{file_name}",
                "role": file["role"],
                "label": file.get("label", ""),
                "movement_index": None
            })
        
        # Save metadata.json
        meta = score["metadata"].copy()
        meta["files"] = files_metadata
        
        meta_path = folder_path / "metadata.json"
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=2, ensure_ascii=False)
            
        print(f"Created score folder and metadata: {score['title']}")
        
    print("Dummy data generation complete!")

if __name__ == "__main__":
    generate_dummy_data()
