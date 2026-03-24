# Periodical Literature Encoding Tracker

FastAPI app for tracking encoding progress of 561 periodical entries.

## Setup

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Run the data loader (only needed once, or when source xlsx changes)
python data_loader.py path/to/Reader_s_Guide_to_periodical_literature__2022.xlsx

# 3. Start the server
uvicorn main:app --reload 
```

Then open http://localhost:8000

## Features

- **Mark Done** — track which entries have been encoded to the system
- **Bookmark** — flag entries for later review
- **Newspaper auto-fill** — there are only 24 unique newspaper logos in the xlsx.
  Type the newspaper name once and it fills all entries sharing the same logo.
- **Book cover image** — attach an image per entry, then download it to upload to the system
- **Copy individual fields** or **Copy All Fields** in system format
- **Progress bar** in header
- **Search** across all text fields
- **Tabs**: All / Pending / Done

## System field mapping

Each card shows which field maps to what in your system:

| Card Label            | System Field  |
|-----------------------|---------------|
| Article Title         | `subject`     |
| Newspaper / Magazine  | `author`      |
| Writer / Author       | `publisher`   |
| Date Published        | `year`        |
| Pages                 | `pages`       |
| Subject Heading       | `title`       |
| Summary               | `summary`     |
| Description           | `description` |

## Data

- Progress is stored in `data/tracker.db` (SQLite)
- Uploaded book cover images are stored in `static/images/`
- Newspaper logos extracted from xlsx are in `static/logos/`
