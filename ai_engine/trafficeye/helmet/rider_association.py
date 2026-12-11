"""Associates detected person bounding boxes with tracked motorcycles."""

from dataclasses import dataclass

from trafficeye.detection.yolo_detector import Detection
from trafficeye.tracking.base import Track, compute_iou


@dataclass(slots=True)
class RiderInfo:
    """Single rider associated with a motorcycle."""

    bbox: tuple[float, float, float, float]
    role: str  # "driver" or "pillion"
    confidence: float


@dataclass(slots=True)
class RiderGroup:
    """Motorcycle track paired with all associated rider boxes."""

    motorcycle_track: Track
    riders: list[RiderInfo]

    @property
    def rider_count(self) -> int:
        """Total number of riders associated with the motorcycle."""
        return len(self.riders)

    @property
    def union_bbox(self) -> tuple[float, float, float, float]:
        """Union bounding box covering motorcycle and all associated riders."""
        boxes = [self.motorcycle_track.bbox, *[r.bbox for r in self.riders]]
        return (
            min(b[0] for b in boxes),
            min(b[1] for b in boxes),
            max(b[2] for b in boxes),
            max(b[3] for b in boxes),
        )


def _rider_overlap_score(
    person_box: tuple[float, float, float, float],
    moto_box: tuple[float, float, float, float],
) -> float:
    px1, py1, px2, py2 = person_box
    mx1, my1, mx2, my2 = moto_box

    iou = compute_iou(person_box, moto_box)
    # Check lower-body overlap & horizontal proximity (riders sit above/inside motorcycle box)
    p_lower = (px1, (py1 + py2) * 0.45, px2, py2)
    inter_x = max(0.0, min(p_lower[2], mx2) - max(p_lower[0], mx1))
    inter_y = max(0.0, min(p_lower[3], my2) - max(p_lower[1], my1))
    p_lower_area = max(1.0, (p_lower[2] - p_lower[0]) * (p_lower[3] - p_lower[1]))
    containment = (inter_x * inter_y) / p_lower_area

    p_cx = (px1 + px2) * 0.5
    m_w = max(1.0, mx2 - mx1)
    horiz_ok = (mx1 - 0.25 * m_w) <= p_cx <= (mx2 + 0.25 * m_w)
    vert_ok = py2 >= my1 - 15.0 and py1 <= my2
    if not (horiz_ok and vert_ok):
        return 0.0
    return max(iou, containment)


def associate_riders(
    tracks: list[Track],
    detections: list[Detection],
    *,
    overlap_thresh: float = 0.15,
) -> dict[int, RiderGroup]:
    """Associate person detections with motorcycle tracks and label driver vs pillion."""
    motorcycles = [t for t in tracks if t.class_name == "motorcycle"]
    persons = [d for d in detections if d.class_name == "person"]

    groups: dict[int, list[Detection]] = {m.track_id: [] for m in motorcycles}
    for person in persons:
        best_moto_id: int | None = None
        best_score = overlap_thresh
        for moto in motorcycles:
            score = _rider_overlap_score(person.bbox, moto.bbox)
            if score >= best_score:
                best_score = score
                best_moto_id = moto.track_id
        if best_moto_id is not None:
            groups[best_moto_id].append(person)

    result: dict[int, RiderGroup] = {}
    for moto in motorcycles:
        matched = groups[moto.track_id]
        # Primary driver typically sits lowest/front-most (largest y2)
        matched.sort(key=lambda d: d.bbox[3], reverse=True)
        riders: list[RiderInfo] = []
        for idx, p in enumerate(matched):
            riders.append(
                RiderInfo(
                    bbox=p.bbox,
                    role="driver" if idx == 0 else "pillion",
                    confidence=p.confidence,
                )
            )
        result[moto.track_id] = RiderGroup(motorcycle_track=moto, riders=riders)
    return result
