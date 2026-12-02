import os
from pathlib import Path

# Paths
# Base path for the backend folder
BACKEND_DIR = Path(__file__).parent.resolve()
# The scores folder is one level up by default
DEFAULT_SCORES_PATH = BACKEND_DIR.parent / "Scores"

# Allow override via environment variable
SCORES_BASE_PATH = Path(os.getenv("SCORES_PATH", DEFAULT_SCORES_PATH)).resolve()
PLAYLISTS_FILE = SCORES_BASE_PATH / "playlists.json"
EMAIL_SETTINGS_FILE = SCORES_BASE_PATH / ".email_settings.json"

# File extensions we care about
SCORE_EXTENSIONS = {".pdf", ".xml", ".musicxml", ".mxl", ".mscz", ".sib"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".aiff", ".wma"}
SUPPORTED_EXTENSIONS = SCORE_EXTENSIONS | AUDIO_EXTENSIONS

# Filenames
METADATA_FILENAME = "metadata.json"
THUMBNAIL_FILENAME = ".thumbnail.png"
THUMBNAIL_WIDTH = 300

# Presets for the frontend forms and metadata
TYPES = [
    "Sonata", "Concerto", "Symphony", "Suite", "Étude", "Prelude", "Fugue",
    "Fantasia", "Rhapsody", "Ballade", "Nocturne", "Scherzo", "Minuet",
    "Rondo", "Aria", "Lied", "Mass", "Requiem", "Overture", "Divertimento",
    "Serenade", "Caprice", "Variation", "Bagatelle", "Impromptu", "Intermezzo",
    "Polonaise", "Mazurka", "Waltz", "March", "Toccata", "Chaconne",
    "Passacaglia", "Canon", "Invention"
]

PERIODS = [
    "Baroque", "Classical", "Romantic", "Impressionist", "Modern",
    "Contemporary", "Renaissance", "20th Century"
]

INSTRUMENTS = [
    "Piano", "Violin", "Viola", "Cello", "Double Bass", "Flute", "Oboe",
    "Clarinet", "Bassoon", "French Horn", "Trumpet", "Trombone", "Tuba",
    "Harp", "Guitar", "Organ", "Harpsichord", "Percussion", "Timpani",
    "Soprano", "Alto", "Tenor", "Baritone", "Bass", "Choir", "Orchestra"
]

INSTRUMENTATION_CATEGORIES = [
    "solo", "accompanied", "chamber", "orchestra", "vocal"
]
