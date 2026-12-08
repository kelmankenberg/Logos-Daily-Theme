"""Isolated action helper for the History mouse-interaction checks."""

import json
from pathlib import Path
import sys


print(json.dumps({
    "config": {"time": "07:00", "retention": "month", "enabled": True, "apply_enabled": True},
    "history": [{
        "id": "archived", "title": "Archived theme", "day": "2026-12-02",
        "thumbnail": str(Path(__file__).with_name("thumbnail.svg")),
    }],
    "active": "logos-daily-theme",
    "active_entry": "archived",
    "test_action": sys.argv[1:],
}))
