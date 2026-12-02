import os
import json
import hashlib
import threading
from pathlib import Path
from typing import Optional

from .config import SUPPORTED_EXTENSIONS, METADATA_FILENAME, AUDIO_EXTENSIONS
from .thumbnails import ensure_thumbnail

def get_md5_hash(text: str) -> str:
    return hashlib.md5(text.encode('utf-8')).hexdigest()


def scan_scores(base_path: Path) -> list[dict]:
    """
    Recursively scans the base_path for scores.
    A score is a directory containing at least one supported file.
    """
    if not base_path.exists():
        base_path.mkdir(parents=True, exist_ok=True)
        return []

    scores = []
    
    # Walk the directory tree
    for root, dirs, files in os.walk(base_path):
        # Ignore hidden directories (e.g. .git)
        dirs[:] = [d for d in dirs if not d.startswith('.')]
        
        current_dir = Path(root)
        
        # Check if this directory contains any supported score files
        score_files = [f for f in files if Path(f).suffix.lower() in SUPPORTED_EXTENSIONS]
        
        if score_files:
            relative_folder = current_dir.relative_to(base_path).as_posix()
            if relative_folder == ".":
                relative_folder = ""
                
            score_id = get_md5_hash(relative_folder)
            
            # Read metadata if present
            metadata = {}
            metadata_path = current_dir / METADATA_FILENAME
            if metadata_path.exists():
                try:
                    with open(metadata_path, 'r', encoding='utf-8') as f:
                        metadata = json.load(f)
                except Exception as e:
                    print(f"Error reading metadata in {current_dir}: {e}")

            # Fallbacks
            title = metadata.get("title") or current_dir.name
            
            # Organize files
            metadata_files = metadata.get("files", [])
            file_entries = []
            
            for file in score_files:
                file_path_obj = current_dir / file
                rel_path = file_path_obj.relative_to(base_path).as_posix()
                
                # Try to find this file in metadata.json 'files' array
                meta_file = next((f for f in metadata_files if f.get("name") == file), None)
                
                ext = file_path_obj.suffix.lower()
                default_role = "audio" if ext in AUDIO_EXTENSIONS else "score"
                role = default_role
                label = None
                edition = None
                movement = None
                if meta_file:
                    role = meta_file.get("role", default_role)
                    label = meta_file.get("label")
                    edition = meta_file.get("edition")
                    movement = meta_file.get("movement")
                    
                file_entries.append({
                    "name": file,
                    "ext": file_path_obj.suffix.lower(),
                    "path": rel_path,
                    "role": role,
                    "label": label,
                    "movement": movement,
                    "movement_index": meta_file.get("movement_index") if meta_file else None,
                    "edition": edition
                })

            # Check/generate thumbnail
            thumbnail_file = ensure_thumbnail(current_dir)
            
            score_entry = {
                "id": score_id,
                "title": title,
                "composer": metadata.get("composer"),
                "type": metadata.get("type"),
                "period": metadata.get("period"),
                "year": metadata.get("year"),
                "date": metadata.get("date"),
                "catalog": metadata.get("catalog"),
                "opus": metadata.get("opus"),
                "number_of_movements": metadata.get("number_of_movements"),
                "movements": metadata.get("movements", []),
                "playlists": metadata.get("playlists", []),
                "details": metadata.get("details", {}),
                "instrumentation": metadata.get("instrumentation"),
                "practice_sessions": metadata.get("practice_sessions", []),
                "folder": relative_folder,
                "files": file_entries,
                "has_thumbnail": bool(thumbnail_file)
            }
            
            scores.append(score_entry)

    # Sort scores alphabetically by title
    scores.sort(key=lambda s: s["title"].lower())
    return scores


class ScoreCache:
    def __init__(self, base_path: Path):
        self.base_path = base_path
        self._playlists: list[str] = []
        self.db_path = base_path / 'library.db'
        self._local = threading.local()

    @property
    def conn(self):
        if not getattr(self._local, 'conn', None):
            from .database import get_connection, init_db
            self._local.conn = get_connection(self.db_path)
            init_db(self._local.conn)
        return self._local.conn
        
    def load_playlists(self):
        import json
        from .config import PLAYLISTS_FILE
        if PLAYLISTS_FILE.exists():
            try:
                with open(PLAYLISTS_FILE, "r", encoding="utf-8") as f:
                    self._playlists = json.load(f)
            except Exception:
                self._playlists = []
        else:
            self._playlists = []

    def save_playlists(self):
        import json
        from .config import PLAYLISTS_FILE
        try:
            with open(PLAYLISTS_FILE, "w", encoding="utf-8") as f:
                json.dump(self._playlists, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"Error saving playlists: {e}")

    def connect(self):
        _ = self.conn

    def initialize(self):
        self.load_playlists()
        self.connect()
        count = self.conn.execute("SELECT COUNT(*) FROM scores").fetchone()[0]
        if count == 0:
            self.refresh()

    def refresh(self):
        self.load_playlists()
        self.connect()
        scores = scan_scores(self.base_path)
        from .database import upsert_score
        
        with self.conn:
            self.conn.execute("DELETE FROM scores")
            self.conn.execute("DELETE FROM score_search")
            for s in scores:
                upsert_score(self.conn, s)
        
    def get_all(self) -> list[dict]:
        self.connect()
        rows = self.conn.execute("SELECT json_data FROM scores ORDER BY title COLLATE NOCASE").fetchall()
        import json
        return [json.loads(row["json_data"]) for row in rows]
        
    def get_by_id(self, score_id: str) -> Optional[dict]:
        self.connect()
        row = self.conn.execute("SELECT json_data FROM scores WHERE id = ?", (score_id,)).fetchone()
        if row:
            import json
            return json.loads(row["json_data"])
        return None
        
    def search(self, query: str) -> list[dict]:
        self.connect()
        from .search import parse_query
        filters, text_query = parse_query(query)
        
        sql = "SELECT scores.json_data FROM scores"
        params = []
        
        where_clauses = []
        if text_query:
            # FTS5 match
            sql += " JOIN score_search ON scores.id = score_search.score_id"
            
            # Format text_query for FTS5 prefix matching
            # e.g., "beethov" -> "beethov*"
            # Avoid breaking if quotes are used
            fts_parts = []
            for word in text_query.split():
                clean_word = word.replace('"', '').replace("'", "")
                if clean_word:
                    fts_parts.append(f'"{clean_word}"*')
            
            if fts_parts:
                fts_query = " ".join(fts_parts)
                where_clauses.append("score_search.search_text MATCH ?")
                params.append(fts_query)
        
        if filters:
            # Use json_extract for field filtering
            for field, values in filters.items():
                field_clauses = []
                for val in values:
                    # SQLite json_extract doesn't handle deep nested arrays easily with simple LIKE,
                    # so we fallback to a simpler LIKE on the full json_data for complex fields,
                    # or exact matching for simple fields
                    if field in ["composer", "title", "type", "period", "year"]:
                        field_clauses.append(f"LOWER(json_extract(scores.json_data, '$.{field}')) LIKE ?")
                        params.append(f"%{val.lower()}%")
                    elif field == "playlist":
                        # We use json_each or just a LIKE on the JSON string for simplicity
                        field_clauses.append("LOWER(json_extract(scores.json_data, '$.playlists')) LIKE ?")
                        params.append(f"%{val.lower()}%")
                    else:
                        # Generic fallback for other fields (catalog, instrumentation, etc)
                        field_clauses.append("LOWER(scores.json_data) LIKE ?")
                        params.append(f"%{val.lower()}%")
                
                if field_clauses:
                    where_clauses.append("(" + " AND ".join(field_clauses) + ")")
        
        if where_clauses:
            sql += " WHERE " + " AND ".join(where_clauses)
            
        sql += " ORDER BY scores.title COLLATE NOCASE"
        
        rows = self.conn.execute(sql, params).fetchall()
        import json
        return [json.loads(row["json_data"]) for row in rows]
        
    def get_used_values(self) -> dict:
        self.connect()
        rows = self.conn.execute("SELECT json_data FROM scores").fetchall()
        import json
        
        composers = set()
        types = set()
        periods = set()
        instruments = set()
        playlists = set()
        titles = set()
        keys = set()
        movement_titles = set()
        movement_tempos = set()
        movement_keys = set()
        part_labels = set()
        editions = set()
        file_movements = set()
        dedications = set()
        links = set()
        notes = set()
        years = set()
        dates = set()
        catalog_numbers = set()
        
        for row in rows:
            score = json.loads(row["json_data"])
            if score.get("title"):
                titles.add(score["title"])
            if score.get("year"):
                years.add(str(score["year"]))
            if score.get("date"):
                dates.add(str(score["date"]))
            catalog = score.get("catalog") or {}
            if isinstance(catalog, dict) and catalog.get("number"):
                catalog_numbers.add(str(catalog["number"]))
            if score.get("composer"):
                composers.add(score["composer"])
            if score.get("type"):
                types.add(score["type"])
            if score.get("period"):
                periods.add(score["period"])

            details = score.get("details") or {}
            if isinstance(details, dict):
                for field, values in (("key", keys), ("dedication", dedications), ("links", links), ("notes", notes)):
                    if details.get(field):
                        values.add(str(details[field]))

            for movement in score.get("movements", []) or []:
                if not isinstance(movement, dict):
                    continue
                for field, values in (("title", movement_titles), ("tempo", movement_tempos), ("key", movement_keys)):
                    if movement.get(field):
                        values.add(str(movement[field]))

            for file_info in score.get("files", []) or []:
                if not isinstance(file_info, dict):
                    continue
                for field, values in (("label", part_labels), ("edition", editions), ("movement", file_movements)):
                    if file_info.get(field):
                        values.add(str(file_info[field]))
                
            inst_data = score.get("instrumentation")
            if inst_data and isinstance(inst_data, dict):
                insts = inst_data.get("instruments", [])
                for inst in insts:
                    instruments.add(inst)

            for playlist in score.get("playlists", []) or []:
                playlists.add(playlist)
                    
        return {
            "used_composers": sorted(list(composers)),
            "used_types": sorted(list(types)),
            "used_periods": sorted(list(periods)),
            "used_instruments": sorted(list(instruments)),
            "used_playlists": sorted(list(playlists)),
            "used_titles": sorted(list(titles), key=str.casefold),
            "used_keys": sorted(list(keys), key=str.casefold),
            "used_movement_titles": sorted(list(movement_titles), key=str.casefold),
            "used_movement_tempos": sorted(list(movement_tempos), key=str.casefold),
            "used_movement_keys": sorted(list(movement_keys), key=str.casefold),
            "used_part_labels": sorted(list(part_labels), key=str.casefold),
            "used_editions": sorted(list(editions), key=str.casefold),
            "used_file_movements": sorted(list(file_movements), key=str.casefold),
            "used_dedications": sorted(list(dedications), key=str.casefold),
            "used_links": sorted(list(links), key=str.casefold),
            "used_notes": sorted(list(notes), key=str.casefold),
            "used_years": sorted(list(years), key=str.casefold),
            "used_dates": sorted(list(dates), key=str.casefold),
            "used_catalog_numbers": sorted(list(catalog_numbers), key=str.casefold)
        }

    def get_playlists_with_counts(self) -> list[dict]:
        self.connect()
        rows = self.conn.execute("SELECT json_data FROM scores").fetchall()
        import json
        
        playlist_counts = {p: 0 for p in self._playlists}
        for row in rows:
            score = json.loads(row["json_data"])
            for p in score.get("playlists", []) or []:
                if p not in playlist_counts:
                    playlist_counts[p] = 0
                    self._playlists.append(p)
                    self.save_playlists()
                playlist_counts[p] += 1
        return sorted(
            [{"name": name, "count": count} for name, count in playlist_counts.items()],
            key=lambda p: p["name"].lower()
        )

    def add_playlist(self, name: str):
        name = name.strip()
        if name and name not in self._playlists:
            self._playlists.append(name)
            self.save_playlists()

    def rename_playlist_registry(self, old_name: str, new_name: str):
        new_name = new_name.strip()
        if old_name in self._playlists and new_name:
            self._playlists = [new_name if p == old_name else p for p in self._playlists]
            self.save_playlists()

    def delete_playlist_registry(self, name: str):
        if name in self._playlists:
            self._playlists.remove(name)
            self.save_playlists()
