import os
import sys
import json
import shutil
import subprocess
import mimetypes
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from .config import (
    SCORES_BASE_PATH, SUPPORTED_EXTENSIONS, AUDIO_EXTENSIONS, THUMBNAIL_FILENAME,
    TYPES, PERIODS, INSTRUMENTS, INSTRUMENTATION_CATEGORIES
)
from .scanner import ScoreCache
from .organizer import (
    build_score_filename,
    create_score_folder,
    read_metadata,
    rename_score_files,
    save_metadata,
    unique_file_path,
    move_score_folder,
)
from .thumbnails import ensure_thumbnail
from .compressor import optimize_pdf_file
from .email_service import (
    get_public_email_settings,
    save_email_settings,
    test_smtp_connection,
    send_pdf_email,
)

app = FastAPI(title="Musical Scores Manager")

# CORS for local dev
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global cache
cache = ScoreCache(SCORES_BASE_PATH)

@app.on_event("startup")
async def startup_event():
    cache.initialize()

# Models
class OpenRequest(BaseModel):
    path: str

class UpdateScoreRequest(BaseModel):
    title: str
    composer: Optional[str] = None
    type: Optional[str] = None
    period: Optional[str] = None
    year: Optional[str] = None
    date: Optional[str] = None
    catalog: Optional[dict] = None
    opus: Optional[str] = None
    number_of_movements: Optional[int] = None
    movements: Optional[list] = None
    playlists: Optional[list] = None
    details: Optional[dict] = None
    instrumentation: Optional[dict] = None
    files: Optional[list] = None  # to update roles/labels

class PracticeSessionRequest(BaseModel):
    date: str
    duration_seconds: int
    movement: Optional[str] = ""
    part: Optional[str] = ""
    tempo_bpm: Optional[int] = None
    passage: Optional[str] = ""
    notes: Optional[str] = ""

class CreatePlaylistRequest(BaseModel):
    name: str

class RenamePlaylistRequest(BaseModel):
    new_name: str

class EmailSettingsRequest(BaseModel):
    host: str
    port: int = 587
    security: str = "tls"
    from_email: str
    from_name: Optional[str] = "Score Viewer"
    username: Optional[str] = ""
    password: Optional[str] = None
    clear_password: Optional[bool] = False

class TestEmailSettingsRequest(BaseModel):
    host: Optional[str] = None
    port: Optional[int] = None
    security: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None

class SendEmailPdfRequest(BaseModel):
    to: str
    subject: str
    message: Optional[str] = ""
    file_path: str
    send_as_link: Optional[bool] = False
    compress: Optional[bool] = True

# --- Endpoints ---

@app.get("/api/scores")
def get_scores(q: str = ""):
    if q:
        return cache.search(q)
    return cache.get_all()

@app.get("/api/scores/{score_id}")
def get_score(score_id: str):
    score = cache.get_by_id(score_id)
    if not score:
        raise HTTPException(status_code=404, detail="Score not found")
    return score

@app.post("/api/scores")
async def create_score(
    title: str = Form(...),
    composer: Optional[str] = Form(None),
    type: Optional[str] = Form(None),
    period: Optional[str] = Form(None),
    year: Optional[str] = Form(None),
    date: Optional[str] = Form(None),
    catalog: Optional[str] = Form(None),
    opus: Optional[str] = Form(None),
    number_of_movements: Optional[int] = Form(None),
    movements: Optional[str] = Form(None),
    playlists: Optional[str] = Form(None),
    details: Optional[str] = Form(None),
    instrumentation_category: Optional[str] = Form(None),
    instruments: Optional[str] = Form(None), # Comma separated
    file_roles: str = Form(...), # JSON string of list of dicts
    compress_pdf: bool = Form(True),
    files: list[UploadFile] = File(...)
):
    folder = create_score_folder(SCORES_BASE_PATH, composer, title)
    
    inst_dict = None
    if instrumentation_category:
        inst_list = [i.strip() for i in instruments.split(",")] if instruments else []
        inst_dict = {
            "category": instrumentation_category,
            "instruments": [i for i in inst_list if i]
        }
        
    roles_list = json.loads(file_roles)
    
    meta_files = []
    
    used_names: set[str] = set()
    for i, file in enumerate(files):
        role_info = roles_list[i] if i < len(roles_list) else {}
        file_ext = Path(file.filename).suffix.lower()
        default_role = "audio" if file_ext in AUDIO_EXTENSIONS else "score"
        file_info = {
            "role": role_info.get("role", default_role),
            "label": role_info.get("label"),
            "movement": role_info.get("movement"),
            "edition": role_info.get("edition")
        }
        filename = build_score_filename(composer, title, file_info, file.filename)
        file_path = unique_file_path(folder, filename, used_names)

        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        if compress_pdf and file_path.suffix.lower() == ".pdf":
            try:
                optimize_pdf_file(file_path)
            except Exception as e:
                print(f"Warning: PDF optimization failed for {file_path.name}: {e}")

        meta_files.append({
            "name": file_path.name,
            **file_info,
        })
        
    metadata = {
        "title": title,
        "composer": composer,
        "type": type,
        "period": period,
        "year": year,
        "date": date,
        "catalog": json.loads(catalog) if catalog else None,
        "opus": opus,
        "number_of_movements": number_of_movements,
        "movements": json.loads(movements) if movements else [],
        "playlists": json.loads(playlists) if playlists else [],
        "details": json.loads(details) if details else {},
        "instrumentation": inst_dict,
        "files": meta_files
    }
    
    save_metadata(folder, metadata)
    ensure_thumbnail(folder)
    
    cache.refresh()
    
    # Return the newly created score if we can find it
    for s in cache.get_all():
        if s["title"] == title and s["composer"] == composer:
            return s
            
    return {"message": "Score created"}

@app.put("/api/scores/{score_id}")
def update_score(score_id: str, data: UpdateScoreRequest):
    score = cache.get_by_id(score_id)
    if not score:
        raise HTTPException(status_code=404, detail="Score not found")
        
    folder = SCORES_BASE_PATH / score["folder"]
    
    # Check if we need to move the folder
    new_folder = move_score_folder(folder, data.composer, data.title, SCORES_BASE_PATH)
    
    metadata = read_metadata(new_folder) or {}
    metadata.update({
        "title": data.title,
        "composer": data.composer,
        "type": data.type,
        "period": data.period,
        "year": data.year,
        "date": data.date,
        "catalog": data.catalog,
        "opus": data.opus,
        "number_of_movements": data.number_of_movements,
        "movements": data.movements or [],
        "playlists": data.playlists or [],
        "details": data.details or {},
        "instrumentation": data.instrumentation,
    })
    
    metadata["files"] = rename_score_files(
        new_folder,
        data.composer,
        data.title,
        data.files if data.files is not None else metadata.get("files") or score.get("files", []),
    )
        
    save_metadata(new_folder, metadata)
    cache.refresh()
    updated_score = cache.get_by_id(score_id)
    if updated_score:
        return updated_score

    relative_folder = new_folder.relative_to(SCORES_BASE_PATH).as_posix()
    return next((s for s in cache.get_all() if s.get("folder") == relative_folder), None)

@app.delete("/api/scores/{score_id}")
def delete_score(score_id: str):
    score = cache.get_by_id(score_id)
    if not score:
        raise HTTPException(status_code=404, detail="Score not found")
        
    folder = SCORES_BASE_PATH / score["folder"]
    if folder.exists() and folder.is_relative_to(SCORES_BASE_PATH):
        shutil.rmtree(folder)
        
        # Cleanup parent if empty
        parent = folder.parent
        if parent != SCORES_BASE_PATH and not any(parent.iterdir()):
            try:
                parent.rmdir()
            except OSError:
                pass
                
    cache.refresh()
    return {"message": "Deleted successfully"}

@app.post("/api/scores/{score_id}/files")
async def upload_files(
    score_id: str,
    file_roles: str = Form(...),
    compress_pdf: bool = Form(True),
    files: list[UploadFile] = File(...)
):
    score = cache.get_by_id(score_id)
    if not score:
        raise HTTPException(status_code=404, detail="Score not found")
        
    folder = SCORES_BASE_PATH / score["folder"]
    metadata = read_metadata(folder) or {}
    meta_files = metadata.get("files", [])
    
    roles_list = json.loads(file_roles)
    
    used_names = {f.get("name", "").lower() for f in meta_files if f.get("name")}
    for i, file in enumerate(files):
        role_info = roles_list[i] if i < len(roles_list) else {}
        file_ext = Path(file.filename).suffix.lower()
        default_role = "audio" if file_ext in AUDIO_EXTENSIONS else "score"
        file_info = {
            "role": role_info.get("role", default_role),
            "label": role_info.get("label"),
            "movement": role_info.get("movement"),
            "edition": role_info.get("edition")
        }
        filename = build_score_filename(
            metadata.get("composer"),
            metadata.get("title") or score.get("title") or "Untitled",
            file_info,
            file.filename,
        )
        file_path = unique_file_path(folder, filename, used_names)

        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        if compress_pdf and file_path.suffix.lower() == ".pdf":
            try:
                optimize_pdf_file(file_path)
            except Exception as e:
                print(f"Warning: PDF optimization failed for {file_path.name}: {e}")
        
        # Check if updating existing or adding new
        existing = next((f for f in meta_files if f.get("name") == file_path.name), None)
        if existing:
            existing["role"] = role_info.get("role", "score")
            existing["label"] = role_info.get("label")
            existing["movement"] = role_info.get("movement")
            existing["edition"] = role_info.get("edition")
        else:
            meta_files.append({
                "name": file_path.name,
                **file_info,
            })
            
    metadata["files"] = meta_files
    save_metadata(folder, metadata)
    ensure_thumbnail(folder)
    
    cache.refresh()
    return cache.get_by_id(score_id)

@app.delete("/api/scores/{score_id}/files/{filename}")
def delete_file(score_id: str, filename: str):
    score = cache.get_by_id(score_id)
    if not score:
        raise HTTPException(status_code=404, detail="Score not found")
        
    folder = SCORES_BASE_PATH / score["folder"]
    file_path = folder / filename
    
    if file_path.exists() and file_path.is_relative_to(SCORES_BASE_PATH):
        file_path.unlink()
        
    metadata = read_metadata(folder)
    if metadata and "files" in metadata:
        metadata["files"] = [f for f in metadata["files"] if f.get("name") != filename]
        save_metadata(folder, metadata)
        
    cache.refresh()
    return cache.get_by_id(score_id)

@app.post("/api/scores/{score_id}/files/{filename}/compress")
def compress_score_file(score_id: str, filename: str):
    score = cache.get_by_id(score_id)
    if not score:
        raise HTTPException(status_code=404, detail="Score not found")
        
    folder = SCORES_BASE_PATH / score["folder"]
    file_path = (folder / filename).resolve()
    
    if not file_path.is_relative_to(SCORES_BASE_PATH):
        raise HTTPException(status_code=403, detail="Access denied")
        
    if not file_path.exists() or not file_path.is_file():
        raise HTTPException(status_code=404, detail="File not found")
        
    if file_path.suffix.lower() != ".pdf":
        raise HTTPException(status_code=400, detail="Only PDF files can be compressed")
        
    res = optimize_pdf_file(file_path)
    ensure_thumbnail(folder)
    cache.refresh()
    
    return {
        "success": True,
        "result": res,
        "score": cache.get_by_id(score_id)
    }

@app.get("/api/files/{file_path:path}")
def get_file(file_path: str):
    full_path = (SCORES_BASE_PATH / file_path).resolve()
    
    # Path traversal protection
    if not full_path.is_relative_to(SCORES_BASE_PATH):
        raise HTTPException(status_code=403, detail="Access denied")
        
    if not full_path.exists() or not full_path.is_file():
        raise HTTPException(status_code=404, detail="File not found")
        
    # Attempt to determine media type
    ext = full_path.suffix.lower()
    guessed_type, _ = mimetypes.guess_type(str(full_path))
    if guessed_type:
        media_type = guessed_type
    elif ext == ".pdf":
        media_type = "application/pdf"
    elif ext in [".xml", ".musicxml"]:
        media_type = "application/xml"
    else:
        media_type = "application/octet-stream"
        
    return FileResponse(full_path, media_type=media_type)

@app.get("/api/thumbnails/{score_id}")
def get_thumbnail(score_id: str):
    score = cache.get_by_id(score_id)
    if not score:
        raise HTTPException(status_code=404, detail="Score not found")
        
    folder = SCORES_BASE_PATH / score["folder"]
    thumb_path = folder / THUMBNAIL_FILENAME
    
    if thumb_path.exists():
        return FileResponse(thumb_path, media_type="image/png")
        
    raise HTTPException(status_code=404, detail="Thumbnail not found")

@app.post("/api/open")
def open_in_native_app(req: OpenRequest):
    clean_path = req.path.lstrip("/\\")
    full_path = (SCORES_BASE_PATH / clean_path).resolve()
    
    if not full_path.is_relative_to(SCORES_BASE_PATH):
        raise HTTPException(status_code=403, detail="Access denied")
        
    if not full_path.exists():
        raise HTTPException(status_code=404, detail="File not found")
        
    try:
        if sys.platform == "win32" or os.name == "nt":
            if hasattr(os, "startfile"):
                os.startfile(str(full_path))
            else:
                subprocess.Popen(["cmd", "/c", "start", "", str(full_path)], shell=True)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(full_path)], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            # Linux / Unix
            opener = shutil.which("xdg-open") or shutil.which("gio")
            if not opener:
                raise HTTPException(status_code=500, detail="No suitable file opener found (xdg-open or gio)")
            
            args = ["gio", "open", str(full_path)] if opener.endswith("gio") else [opener, str(full_path)]
            subprocess.Popen(args, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            
        return {"success": True, "message": f"Opened {full_path.name}"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to open: {e}")

@app.post("/api/rescan")
def rescan():
    cache.refresh()
    return {"message": "Rescanned successfully"}

@app.get("/api/suggestions")
def get_suggestions():
    used = cache.get_used_values()
    return {
        "types": TYPES,
        "periods": PERIODS,
        "instruments": INSTRUMENTS,
        "categories": INSTRUMENTATION_CATEGORIES,
        "used_composers": used["used_composers"],
        "used_types": used["used_types"],
        "used_periods": used["used_periods"],
        "used_instruments": used["used_instruments"],
        "used_playlists": used["used_playlists"],
        "used_titles": used["used_titles"],
        "used_keys": used["used_keys"],
        "used_movement_titles": used["used_movement_titles"],
        "used_movement_tempos": used["used_movement_tempos"],
        "used_movement_keys": used["used_movement_keys"],
        "used_part_labels": used["used_part_labels"],
        "used_editions": used["used_editions"],
        "used_file_movements": used["used_file_movements"],
        "used_dedications": used["used_dedications"],
        "used_links": used["used_links"],
        "used_notes": used["used_notes"],
        "used_years": used["used_years"],
        "used_dates": used["used_dates"],
        "used_catalog_numbers": used["used_catalog_numbers"],
        "catalog_labels": ["Op.", "BWV", "RV", "K.", "Hob.", "D.", "HWV", "TWV", "WoO"]
    }

@app.post("/api/scores/{score_id}/practice")
def save_practice_session(score_id: str, data: PracticeSessionRequest):
    score = cache.get_by_id(score_id)
    if not score:
        raise HTTPException(status_code=404, detail="Score not found")
    if data.duration_seconds <= 0:
        raise HTTPException(status_code=400, detail="Practice duration must be greater than zero")

    folder = SCORES_BASE_PATH / score["folder"]
    metadata = read_metadata(folder) or {}
    sessions = metadata.get("practice_sessions", [])
    sessions.append(data.model_dump() if hasattr(data, "model_dump") else data.dict())
    metadata["practice_sessions"] = sessions
    save_metadata(folder, metadata)
    cache.refresh()
    return {"practice_sessions": sessions}

@app.get("/api/playlists")
def get_playlists():
    return cache.get_playlists_with_counts()

@app.post("/api/playlists")
def create_playlist(data: CreatePlaylistRequest):
    if not data.name.strip():
        raise HTTPException(status_code=400, detail="Name cannot be empty")
    cache.add_playlist(data.name.strip())
    return {"message": f"Playlist {data.name} created"}

@app.put("/api/playlists/{name:path}")
def rename_playlist(name: str, data: RenamePlaylistRequest):
    if not data.new_name.strip():
        raise HTTPException(status_code=400, detail="Playlist name cannot be empty")
    
    count = 0
    for score in cache.get_all():
        playlists = score.get("playlists", []) or []
        if name in playlists:
            folder = SCORES_BASE_PATH / score["folder"]
            metadata = read_metadata(folder)
            if metadata:
                metadata["playlists"] = [
                    data.new_name.strip() if p == name else p
                    for p in metadata.get("playlists", [])
                ]
                save_metadata(folder, metadata)
                count += 1
    
    cache.rename_playlist_registry(name, data.new_name.strip())
    cache.refresh()
    return {"message": f"Renamed playlist in {count} scores", "count": count}

@app.delete("/api/playlists/{name:path}")
def delete_playlist(name: str):
    count = 0
    for score in cache.get_all():
        playlists = score.get("playlists", []) or []
        if name in playlists:
            folder = SCORES_BASE_PATH / score["folder"]
            metadata = read_metadata(folder)
            if metadata:
                metadata["playlists"] = [
                    p for p in metadata.get("playlists", []) if p != name
                ]
                save_metadata(folder, metadata)
                count += 1
    
    cache.delete_playlist_registry(name)
    cache.refresh()
    return {"message": f"Removed playlist from {count} scores", "count": count}

# --- Email Endpoints ---

@app.get("/api/email/settings")
def get_email_settings_endpoint():
    return get_public_email_settings()

@app.post("/api/email/settings")
def save_email_settings_endpoint(req: EmailSettingsRequest):
    try:
        data = req.model_dump() if hasattr(req, "model_dump") else req.dict()
        return save_email_settings(data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save email settings: {e}")

@app.post("/api/email/test")
def test_email_endpoint(req: Optional[TestEmailSettingsRequest] = None):
    try:
        overrides = None
        if req:
            data = req.model_dump(exclude_unset=True) if hasattr(req, "model_dump") else req.dict(exclude_unset=True)
            overrides = data
        return test_smtp_connection(overrides)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Test failed: {e}")

@app.post("/api/email/send")
def send_email_endpoint(req: SendEmailPdfRequest, request: Request):
    try:
        base_url = str(request.base_url).rstrip("/")
        return send_pdf_email(
            to=req.to,
            subject=req.subject,
            message=req.message or "",
            file_path=req.file_path,
            send_as_link=bool(req.send_as_link),
            compress=bool(req.compress),
            server_base_url=base_url,
        )
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to send email: {e}")

# Mount static files (frontend) at the root
frontend_dir = Path(__file__).parent.parent / "frontend"
if frontend_dir.exists():
    app.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")
