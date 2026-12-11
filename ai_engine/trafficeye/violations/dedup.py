"""Violation deduplication across track IDs and plate numbers within cooldown window."""

from datetime import datetime

from trafficeye.violations.base_rule import ViolationCandidate


class ViolationDeduplicator:
    """Prevents duplicate violation alerts per track or per (plate, violation_code) cooldown."""

    def __init__(self, cooldown_seconds: float = 120.0) -> None:
        self.cooldown_seconds = cooldown_seconds
        self._seen_tracks: set[tuple[int, str]] = set()
        self._seen_plates: dict[tuple[str, str], datetime] = {}

    def should_accept(self, candidate: ViolationCandidate) -> bool:
        """Return True if candidate is not a duplicate for its track or recent plate."""
        track_key = (candidate.track_id, candidate.violation_code)
        if track_key in self._seen_tracks:
            return False

        if candidate.plate_number:
            plate_key = (candidate.plate_number, candidate.violation_code)
            prev_ts = self._seen_plates.get(plate_key)
            if (
                prev_ts is not None
                and (candidate.detected_at - prev_ts).total_seconds() < self.cooldown_seconds
            ):
                return False
            self._seen_plates[plate_key] = candidate.detected_at

        self._seen_tracks.add(track_key)
        return True

    def filter(self, candidates: list[ViolationCandidate]) -> list[ViolationCandidate]:
        """Filter a batch of violation candidates, returning only non-duplicates."""
        return [c for c in candidates if self.should_accept(c)]
