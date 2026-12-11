"""Confidence-weighted multi-frame plate voting across a vehicle track's lifetime."""

from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np

from trafficeye.plates.postprocess import postprocess_plate


@dataclass
class PlateReading:
    """Single-frame OCR observation paired with its crop image."""

    raw_text: str
    normalized_text: str
    confidence: float
    is_valid_format: bool
    state_valid: bool
    crop: np.ndarray | None = None


@dataclass
class PlateVoteResult:
    """Aggregated plate text, confidence, unreadable flag, and sharpest best crop."""

    plate_text: str
    confidence: float
    is_unreadable: bool
    best_crop: np.ndarray | None = None


@dataclass
class TrackPlateAccumulator:
    """Accumulates per-frame plate OCR readings and votes per character position."""

    min_final_confidence: float = 0.65
    country: str = "IN"
    readings: list[PlateReading] = field(default_factory=list)

    def add_reading(
        self,
        raw_text: str,
        confidence: float,
        crop: np.ndarray | None = None,
    ) -> PlateReading:
        """Normalize and record an OCR observation."""
        parsed = postprocess_plate(raw_text, country=self.country)
        boosted_conf = float(confidence)
        if parsed.is_valid_format and parsed.state_valid:
            boosted_conf = min(0.99, boosted_conf * 1.08)
        elif not parsed.is_valid_format:
            boosted_conf = boosted_conf * 0.80

        reading = PlateReading(
            raw_text=raw_text,
            normalized_text=parsed.normalized,
            confidence=boosted_conf,
            is_valid_format=parsed.is_valid_format,
            state_valid=parsed.state_valid,
            crop=crop,
        )
        if reading.normalized_text:
            self.readings.append(reading)
        return reading

    def vote(self) -> PlateVoteResult:
        """Compute confidence-weighted character-position vote across valid readings."""
        if not self.readings:
            return PlateVoteResult("UNREADABLE", 0.0, True, None)

        pool = [r for r in self.readings if r.is_valid_format and r.state_valid]
        if not pool:
            pool = [r for r in self.readings if r.is_valid_format] or self.readings

        # Group by dominant length weighted by confidence
        length_weights: dict[int, float] = defaultdict(float)
        for r in pool:
            length_weights[len(r.normalized_text)] += r.confidence
        target_len = max(length_weights, key=lambda ln: length_weights[ln])
        aligned = [r for r in pool if len(r.normalized_text) == target_len]

        # Per-character confidence-weighted voting
        chars: list[str] = []
        pos_confs: list[float] = []
        for idx in range(target_len):
            char_scores: dict[str, float] = defaultdict(float)
            total_w = 0.0
            for r in aligned:
                ch = r.normalized_text[idx]
                char_scores[ch] += r.confidence
                total_w += r.confidence
            best_ch = max(char_scores, key=lambda c: char_scores[c])
            chars.append(best_ch)
            # Average confidence among supporters of winning char
            supporters = [r.confidence for r in aligned if r.normalized_text[idx] == best_ch]
            avg_supporter_conf = sum(supporters) / max(1, len(supporters))
            agreement = char_scores[best_ch] / max(1e-6, total_w)
            pos_confs.append(avg_supporter_conf * (0.7 + 0.3 * agreement))

        voted_raw = "".join(chars)
        final_parsed = postprocess_plate(voted_raw, country=self.country)
        final_text = final_parsed.normalized or voted_raw
        final_conf = round(min(0.99, sum(pos_confs) / max(1, len(pos_confs))), 4)

        best_crop_reading = max(aligned, key=lambda r: r.confidence)
        if final_conf < self.min_final_confidence or not final_text:
            return PlateVoteResult("UNREADABLE", final_conf, True, best_crop_reading.crop)

        return PlateVoteResult(final_text, final_conf, False, best_crop_reading.crop)
