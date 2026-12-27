# Modified for the independent CAP transport beta, 2026-12-27.
"""Adapt DWD CAP STATUS to the existing HA warning sensor interface."""
from datetime import datetime, timedelta

from .cap_status import Shadow, fetch, instant

def is_commune(region: str) -> bool:
    """Explicit numeric municipality union IDs only."""
    return len(region) == 9 and region.isascii() and region.isdigit() and region.startswith("8")


def warnings(attrs):
    """Match dwdwfsapi's names and timezone-aware calendar values."""
    result = []
    for index in range(1, attrs["warning_count"] + 1):
        p = f"warning_{index}_"
        result.append({
            "event": attrs[p+"name"], "event_code": attrs[p+"type"],
            "level": attrs[p+"level"], "headline": attrs[p+"headline"],
            "description": attrs[p+"description"], "instruction": attrs[p+"instruction"],
            "start_time": instant(attrs[p+"start"]), "end_time": instant(attrs[p+"end"]),
            "parameters": attrs[p+"parameters"], "color": attrs[p+"color"],
        })
    return result


class CapSource:
    """One reader per enabled fixed station. Only polling runs in the executor."""

    def __init__(self, region: str):
        self.warncell_id = int(region)
        self.warncell_name = "DWD " + region
        self._stem = "sensor." + region + "_"
        self._reader = Shadow({region:region})
        self.current_warnings = []
        self.expected_warnings = []
        self.last_update = None
        self.last_fetch = None
        self.quality = "unknown"
        self.error = None
        self.data_valid = False
        self.interval = timedelta(minutes=5)

    def poll(self, reader=fetch, now: datetime | None = None):
        return self._reader.poll(reader, now)

    def apply(self, result):
        self.data_valid = False
        self.interval = timedelta(seconds=result["retry_seconds"])
        self.quality = result["status"]
        self.error = result["error"]
        if self.quality != "ok":
            # Never expose an unavailable feed as warning level zero.
            return
        entities = result["entities"]
        current, future = [
            warnings(entities[self._stem + suffix]["attributes"])
            for suffix in ("aktuelle_warnstufe", "vorwarnstufe")
        ]
        self.last_update = instant(result["published"])
        self.last_fetch = instant(result["last_good_fetch"])
        self.current_warnings, self.expected_warnings = current, future
        self.data_valid = True
