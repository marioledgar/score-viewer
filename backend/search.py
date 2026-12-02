import difflib
import shlex

FIELD_ALIASES = {
    "composer": "composer",
    "comp": "composer",
    "title": "title",
    "type": "type",
    "period": "period",
    "year": "year",
    "date": "date",
    "instrument": "instrument",
    "inst": "instrument",
    "category": "category",
    "catalog": "catalog",
    "cat": "catalog",
    "opus": "opus",
    "op": "opus",
    "bwv": "catalog",
    "rv": "catalog",
    "k": "catalog",
    "movement": "movement",
    "mov": "movement",
    "movements": "movements",
    "playlist": "playlist",
    "folder": "playlist",
    "key": "key",
}

def parse_query(raw_query: str) -> tuple[dict[str, str], str]:
    """
    Extracts field filters like 'composer:Mozart' from the query.
    Returns (filters_dict, remaining_text)
    """
    if not raw_query:
        return {}, ""
        
    filters = {}
    remaining_parts = []

    try:
        parts = shlex.split(raw_query)
    except ValueError:
        parts = raw_query.split()
    
    for part in parts:
        if ":" in part and not part.startswith(":"):
            field, value = part.split(":", 1)
            field = FIELD_ALIASES.get(field.lower())
            if field:
                filters.setdefault(field, []).append(value.lower())
            else:
                remaining_parts.append(part)
        else:
            remaining_parts.append(part)
            
    return filters, " ".join(remaining_parts).lower()

def catalog_text(score: dict) -> str:
    parts = []
    catalog = score.get("catalog")
    if isinstance(catalog, dict):
        parts.append(catalog.get("label") or "")
        parts.append(catalog.get("number") or "")
    parts.append(score.get("opus") or "")
    return " ".join(parts)

def movement_text(score: dict) -> str:
    parts = []
    if score.get("number_of_movements"):
        parts.append(str(score.get("number_of_movements")))
    for movement in score.get("movements", []) or []:
        if isinstance(movement, dict):
            parts.extend([
                str(movement.get("number") or ""),
                movement.get("title") or "",
                movement.get("tempo") or "",
                movement.get("key") or "",
            ])
    return " ".join(parts)

def details_text(score: dict) -> str:
    details = score.get("details")
    if not isinstance(details, dict):
        return ""
    return " ".join(str(v) for v in details.values() if v is not None)

def score_field_text(score: dict, field: str) -> str:
    if field in ["title", "composer", "type", "period", "year", "date", "opus"]:
        return str(score.get(field) or "")
    if field == "instrument":
        inst_data = score.get("instrumentation")
        if inst_data and isinstance(inst_data, dict):
            return " ".join(inst_data.get("instruments", []))
        return ""
    if field == "category":
        inst_data = score.get("instrumentation")
        return inst_data.get("category", "") if isinstance(inst_data, dict) else ""
    if field == "catalog":
        return catalog_text(score)
    if field == "movement":
        return movement_text(score)
    if field == "movements":
        return str(score.get("number_of_movements") or "")
    if field == "playlist":
        return " ".join(score.get("playlists", []) or [])
    if field == "key":
        return " ".join(
            m.get("key", "") for m in score.get("movements", []) or []
            if isinstance(m, dict)
        )
    return ""

def fuzzy_match(text: str | None, query: str) -> bool:
    """
    Checks if all words in the query appear in the text (case-insensitive),
    allowing for minor typos using difflib.
    """
    if not text:
        return not query
    if not query:
        return True
        
    text_lower = text.lower()
    text_words = text_lower.split()
    query_words = query.split()
    
    for q_word in query_words:
        if q_word in text_lower:
            continue
            
        if len(q_word) <= 3:
            return False
            
        # Allow typos using difflib if exact substring match fails
        matches = difflib.get_close_matches(q_word, text_words, n=1, cutoff=0.75)
        if not matches:
            return False
            
    return True

def search_scores(scores: list[dict], raw_query: str) -> list[dict]:
    if not raw_query or not raw_query.strip():
        return scores
        
    filters, text_query = parse_query(raw_query)
    results = []
    
    for score in scores:
        # Apply field filters (AND logic)
        match_filters = True
        for field, filter_values in filters.items():
            val = score_field_text(score, field).lower()
            if not all(filter_val in val for filter_val in filter_values):
                match_filters = False
                break
                    
        if not match_filters:
            continue
            
        # Apply fuzzy text match across all fields
        if text_query:
            searchable_text = []
            searchable_text.append(score.get("title") or "")
            searchable_text.append(score.get("composer") or "")
            searchable_text.append(score.get("type") or "")
            searchable_text.append(score.get("period") or "")
            searchable_text.append(score.get("year") or "")
            searchable_text.append(score.get("date") or "")
            searchable_text.append(catalog_text(score))
            searchable_text.append(movement_text(score))
            searchable_text.extend(score.get("playlists", []) or [])
            searchable_text.append(details_text(score))
            
            inst_data = score.get("instrumentation")
            if inst_data and isinstance(inst_data, dict):
                searchable_text.extend(inst_data.get("instruments", []))
                searchable_text.append(inst_data.get("category", ""))
                
            for file in score.get("files", []):
                searchable_text.append(file.get("name", ""))
                
            combined_text = " ".join(searchable_text)
            
            if not fuzzy_match(combined_text, text_query):
                continue
                
        results.append(score)
        
    return results
