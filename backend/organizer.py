import re
import json
import shutil
from pathlib import Path
from typing import Optional

from .config import METADATA_FILENAME, SUPPORTED_EXTENSIONS

def sanitize_folder_name(name: str) -> str:
    """Removes or replaces characters that are unsafe for filenames/folders."""
    if not name:
        return ""
    # Keep alphanumeric, space, hyphen, underscore, comma
    name = re.sub(r'[^\w\s\-\,]', '', name)
    name = name.strip()
    return name

def to_kebab_case(value: Optional[str]) -> str:
    """Sanitize and convert a filename component to this-case (hyphen-separated) preserving capital letters."""
    if not value:
        return ""
    value = str(value).strip()
    # Remove characters that are unsafe for filenames across OSes
    value = re.sub(r"[<>:\"/\\|?*\x00-\x1f]", "", value)
    # Remove internal brackets, braces, parentheses, quotes
    value = re.sub(r"[\(\)\[\]\{\}'\"]", "", value)
    # Replace dots, spaces, hyphens, and underscores with a single hyphen
    value = re.sub(r"[\s\-\._]+", "-", value)
    return value.strip("-")

def to_snake_case(value: Optional[str]) -> str:
    """Backwards-compatible alias for to_kebab_case."""
    return to_kebab_case(value)

def sanitize_filename_component(value: Optional[str]) -> str:
    """Backwards-compatible alias for to_kebab_case."""
    return to_kebab_case(value)

def build_score_filename(
    composer: Optional[str],
    title: str,
    file_info: dict,
    original_filename: str,
) -> str:
    """
    Builds filenames in this-case preserving capital letters without spaces as:
    {Composer}--{Title}[-({Part}-{Edition}-{Movement})].ext
    """
    composer_part = to_kebab_case(composer) or "Unknown-Composer"
    title_part = to_kebab_case(title) or "Untitled"
    extension = Path(original_filename).suffix.lower()

    descriptor_parts = [
        to_kebab_case(file_info.get("label")),
        to_kebab_case(file_info.get("edition")),
        to_kebab_case(file_info.get("movement")),
    ]
    descriptor_parts = [part for part in descriptor_parts if part]
    descriptor = f"-({'-'.join(descriptor_parts)})" if descriptor_parts else ""

    return f"{composer_part}--{title_part}{descriptor}{extension}"

def unique_file_path(folder: Path, filename: str, reserved_names: Optional[set[str]] = None, exclude_path: Optional[Path] = None) -> Path:
    reserved_names = reserved_names or set()
    candidate = folder / filename
    stem = candidate.stem
    suffix = candidate.suffix
    counter = 2

    while candidate.name.lower() in reserved_names or (candidate.exists() and (exclude_path is None or candidate.resolve() != exclude_path.resolve())):
        candidate = folder / f"{stem}-{counter}{suffix}"
        counter += 1

    reserved_names.add(candidate.name.lower())
    return candidate

def rename_score_files(folder: Path, composer: Optional[str], title: str, files: list[dict]) -> list[dict]:
    renamed_files = []
    reserved_names: set[str] = set()

    for file_info in files:
        current_name = file_info.get("name")
        if not current_name:
            renamed_files.append(file_info)
            continue

        desired_name = build_score_filename(composer, title, file_info, current_name)
        current_path = folder / current_name
        desired_path = folder / desired_name

        if current_name == desired_name:
            reserved_names.add(current_path.name.lower())
            updated_info = dict(file_info)
            updated_info["name"] = current_path.name
            renamed_files.append(updated_info)
            continue

        target_path = unique_file_path(folder, desired_name, reserved_names, exclude_path=current_path)
        updated_info = dict(file_info)

        if current_path.exists():
            # If target_path only differs by case on Windows, we must rename via a temp file
            if current_path.resolve() == target_path.resolve():
                temp_path = unique_file_path(folder, desired_name + ".tmp", reserved_names)
                current_path.rename(temp_path)
                temp_path.rename(target_path)
            else:
                current_path.rename(target_path)
            updated_info["name"] = target_path.name
        elif desired_path.exists():
            reserved_names.add(desired_path.name.lower())
            updated_info["name"] = desired_path.name
        else:
            reserved_names.add(current_name.lower())

        if "path" in updated_info and updated_info.get("name"):
            rel_folder = Path(updated_info["path"]).parent.as_posix()
            updated_info["path"] = f"{rel_folder}/{updated_info['name']}" if rel_folder and rel_folder != "." else updated_info["name"]

        renamed_files.append(updated_info)

    # Clean up files with supported extensions that are not in metadata
    keep_names = {f["name"].lower() for f in renamed_files if f.get("name")}
    if folder.exists():
        for item in folder.iterdir():
            if item.is_file() and item.suffix.lower() in SUPPORTED_EXTENSIONS:
                if item.name.lower() not in keep_names:
                    try:
                        item.unlink()
                    except OSError:
                        pass

    return renamed_files

def create_score_folder(base_path: Path, composer: Optional[str], title: str) -> Path:
    """
    Determines the path and creates the folder for a new score.
    Format: Scores/Composer/Title
    """
    comp_folder = sanitize_folder_name(composer) if composer else "_Uncategorized"
    title_folder = sanitize_folder_name(title)
    
    if not title_folder:
        title_folder = "Untitled"
        
    folder_path = base_path / comp_folder / title_folder
    
    # Handle duplicates by appending a number
    original_path = folder_path
    counter = 1
    while folder_path.exists():
        folder_path = base_path / comp_folder / f"{title_folder} ({counter})"
        counter += 1
        
    folder_path.mkdir(parents=True, exist_ok=True)
    return folder_path

def save_metadata(folder: Path, metadata: dict) -> None:
    metadata_path = folder / METADATA_FILENAME
    with open(metadata_path, 'w', encoding='utf-8') as f:
        json.dump(metadata, f, indent=2, ensure_ascii=False)

def read_metadata(folder: Path) -> Optional[dict]:
    metadata_path = folder / METADATA_FILENAME
    if metadata_path.exists():
        try:
            with open(metadata_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            pass
    return None

def move_score_folder(old_path: Path, new_composer: Optional[str], new_title: str, base_path: Path) -> Path:
    """
    Moves a score folder if the composer or title changed.
    Cleans up empty parent folders.
    """
    comp_folder = sanitize_folder_name(new_composer) if new_composer else "_Uncategorized"
    title_folder = sanitize_folder_name(new_title)
    if not title_folder:
        title_folder = "Untitled"
        
    new_path = base_path / comp_folder / title_folder
    
    if old_path == new_path:
        return old_path
        
    # Handle duplicates
    # If new_path exists and is NOT the same folder (case-insensitively) as old_path,
    # then it is a duplicate of another score's folder.
    original_new_path = new_path
    counter = 1
    while new_path.exists() and (not old_path.exists() or old_path.resolve() != new_path.resolve()):
        new_path = base_path / comp_folder / f"{title_folder} ({counter})"
        counter += 1
        
    new_path.parent.mkdir(parents=True, exist_ok=True)
    
    # If they only differ in casing on Windows, rename via a temporary name
    if old_path.exists() and old_path.resolve() == new_path.resolve():
        temp_path = base_path / comp_folder / f"{title_folder}.tmp"
        temp_counter = 1
        while temp_path.exists():
            temp_path = base_path / comp_folder / f"{title_folder}.tmp ({temp_counter})"
            temp_counter += 1
        shutil.move(str(old_path), str(temp_path))
        shutil.move(str(temp_path), str(new_path))
    else:
        shutil.move(str(old_path), str(new_path))
    
    # Cleanup empty composer folder
    old_parent = old_path.parent
    if old_parent != base_path and not any(old_parent.iterdir()):
        try:
            old_parent.rmdir()
        except OSError:
            pass
            
    return new_path
