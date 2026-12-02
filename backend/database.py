import sqlite3
import json
from pathlib import Path

def get_connection(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db(conn: sqlite3.Connection):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS scores (
            id TEXT PRIMARY KEY,
            title TEXT,
            composer TEXT,
            type TEXT,
            period TEXT,
            year TEXT,
            json_data TEXT
        )
    """)
    conn.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS score_search USING fts5(
            score_id UNINDEXED,
            search_text
        )
    """)
    conn.commit()

def generate_search_text(score: dict) -> str:
    parts = []
    parts.append(score.get("title") or "")
    parts.append(score.get("composer") or "")
    parts.append(score.get("type") or "")
    parts.append(score.get("period") or "")
    parts.append(score.get("year") or "")
    parts.append(score.get("date") or "")
    
    catalog = score.get("catalog")
    if isinstance(catalog, dict):
        parts.append(catalog.get("label") or "")
        parts.append(catalog.get("number") or "")
    elif isinstance(catalog, str):
        parts.append(catalog)
    parts.append(score.get("opus") or "")
    
    if score.get("number_of_movements"):
        parts.append(str(score.get("number_of_movements")))
    for m in score.get("movements", []) or []:
        if isinstance(m, dict):
            parts.extend([
                str(m.get("number") or ""),
                m.get("title") or "",
                m.get("tempo") or "",
                m.get("key") or ""
            ])
            
    parts.extend(score.get("playlists", []) or [])
    
    details = score.get("details")
    if isinstance(details, dict):
        parts.extend(str(v) for v in details.values() if v is not None)
        
    inst = score.get("instrumentation")
    if isinstance(inst, dict):
        parts.extend(inst.get("instruments", []))
        parts.append(inst.get("category", ""))
        
    for f in score.get("files", []):
        parts.append(f.get("name", ""))
        parts.append(f.get("label", ""))
        parts.append(f.get("edition", ""))
        
    clean_parts = [str(p).strip().lower() for p in parts if str(p).strip()]
    return " ".join(clean_parts)

def upsert_score(conn: sqlite3.Connection, score: dict):
    conn.execute("""
        INSERT INTO scores (id, title, composer, type, period, year, json_data)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            title=excluded.title,
            composer=excluded.composer,
            type=excluded.type,
            period=excluded.period,
            year=excluded.year,
            json_data=excluded.json_data
    """, (
        score["id"],
        score.get("title"),
        score.get("composer"),
        score.get("type"),
        score.get("period"),
        score.get("year"),
        json.dumps(score, ensure_ascii=False)
    ))
    
    conn.execute("DELETE FROM score_search WHERE score_id = ?", (score["id"],))
    conn.execute("""
        INSERT INTO score_search (score_id, search_text)
        VALUES (?, ?)
    """, (
        score["id"],
        generate_search_text(score)
    ))
    conn.commit()

def delete_score(conn: sqlite3.Connection, score_id: str):
    conn.execute("DELETE FROM scores WHERE id = ?", (score_id,))
    conn.execute("DELETE FROM score_search WHERE score_id = ?", (score_id,))
    conn.commit()
