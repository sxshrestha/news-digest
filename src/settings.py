"""
All the knobs for the app live here, so you never have to hunt through code
to change behaviour or cost.
"""

# Which Claude model writes the digest. Sonnet is a good balance of quality
# and cost for research + writing. Haiku is cheaper but weaker at this.
MODEL = "claude-sonnet-5-5"

# How often the digest refreshes on its own (in days).
# The scheduler wakes up every day but only calls the API when this many
# days have passed since the last digest. A manual refresh ignores this.
# Each digest also covers this many days of news.
# Changed from 3 to 5 on Dec 1 to cut cost (about 6 runs a month instead of 10).
UPDATE_EVERY_DAYS = 5

# --- Cost controls -----------------------------------------------------------
# Each web search costs a flat fee (about $0.01) plus the tokens of the
# results. Each fetched article adds its text as input tokens.
# These caps stop a single run from getting expensive.
# First real run (Nov 23) with these caps: $1.02.
MAX_WEB_SEARCHES = 12       # searches per run
MAX_WEB_FETCHES = 10        # full articles read per run
MAX_FETCH_TOKENS = 8000    # cap on how much of each article is read
MAX_OUTPUT_TOKENS = 12000  # cap on how long Claude's answer can be

# Where the output files go. GitHub Pages serves the "docs" folder.
OUTPUT_DIR = "docs"
DATA_FILE = "docs/digest.json"
PAGE_FILE = "docs/index.html"

# Times on the page are shown in this timezone.
TIMEZONE = "America/New_York"
