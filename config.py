from os import getenv

# Superthread Configuration & ID Mapping
TEAM_ID = "t3SJYXJN"
PROJECT_ID = "2"
BASE_URL = "https://api.superthread.com/v1"

# Boards Mapping
BOARDS = {
    "Tech Team": "4",
    "Social Media Team": "5",
    "Solutions Team": "6",
    "Event Team": "7"
}

# Column Names (Standard for your workspace)
COLUMN_NAMES = ["Ideas", "To-do", "Doing", "Done", "Canceled"]

# Column ID Mapping for each Board
BOARD_COLUMNS = {
    "4": ["16", "17", "18", "19", "20"], # Tech
    "5": ["21", "22", "23", "24", "25"], # Social Media
    "6": ["26", "27", "28", "29", "30"], # Solutions
    "7": ["31", "32", "33", "34", "35"]  # Event
}

# /meeting (names are matched ignoring caps)
MEETING_AUDIENCE_ROLES = ["Core Team", "Tech Team", "Solutions Team", "Social Media Team", "Event Team"]
MEETING_EVERYONE_ROLE = "Core Team"  # already covers everyone, so it can't be mixed with the others
# categories /meeting works in, right click a category > copy id
MEETING_CATEGORY_IDS = [
    881622737444040754,   # core channels (----🔑Team🔑----)
    1081183179400032307,  # bot testing
]
MEETING_TIMEZONE = "Europe/Budapest"
MEETING_FIRST_SLOT = "09:00"
MEETING_LAST_SLOT = "20:30"
MEETING_DEFAULT_DURATION = 60  # minutes, has to be one of the DURATIONS in commands/meeting.py
MEETING_REMINDER_CHANNEL_ID = 881621203587047472  # #meeting-plans
MEETING_REMINDER_HOURS = [12, 1]  # hours before the meeting, if 12 is too soon it tries 1
MEETING_REMINDER_MIN_GAP = 1  # hours, a reminder right after the announcement is pointless

# weekly activity log reminder, sundays at noon budapest time
LOG_REMINDER_ACTIVE = False  # False turns the weekly reminder off
LOG_REMINDER_CHANNEL_ID = 881622839537569813
LOG_REMINDER_ROLE = "Tech Team"

# /ask, gemini free tier for now
ASK_MODEL = "gemini-3.5-flash-lite"
ASK_CATEGORY_IDS = [
    1081183179400032307,  # bot testing, only here while we try it out
]
ASK_COOLDOWN = 30  # seconds between questions per person, the free quota runs out fast lol

# /ask knowledge base, the notes live in knowledge/ in this repo (see knowledge/README.md)
KB_REPO = "gdg-oc-bme/GDSCommander"
KB_BRANCH = "main"
KB_PATH = "knowledge"
KB_SYNC_MINUTES = 30
EMBED_MODEL = "gemini-embedding-001"
EMBED_DIM = 768
ASK_TOP_K = 5  # how many notes go to gemini
ASK_MIN_SCORE = 0.6  # cosine similarity, tune with ai/eval.py
KB_ADMIN_ROLE = "Core Team"  # can use /kb-status and /kb-sync


# these read the env when called, so it doesn't matter if .env got loaded before or after this file
def kb_source():
    # "github" in prod, "local" reads ./knowledge from disk
    return getenv("KB_SOURCE") or ("github" if getenv("ENV") == "PROD" else "local")


def kb_branch():
    return getenv("KB_BRANCH") or KB_BRANCH


def get_column_id(board_id, column_name):
    """Helper to find the specific API ID for a column name on a board."""
    if board_id not in BOARD_COLUMNS:
        return None
    try:
        idx = COLUMN_NAMES.index(column_name)
        return BOARD_COLUMNS[board_id][idx]
    except (ValueError, IndexError):
        return None
