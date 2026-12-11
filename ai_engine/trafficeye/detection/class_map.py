"""Configurable class ID mapping for COCO and custom traffic models."""

DEFAULT_COCO_CLASS_MAP: dict[int, str] = {
    0: "person",
    1: "bicycle",
    2: "car",
    3: "motorcycle",
    5: "bus",
    7: "truck",
    9: "traffic_light",
}

VEHICLE_CLASSES: frozenset[str] = frozenset(
    {"bicycle", "car", "motorcycle", "bus", "truck", "auto_rickshaw", "e_rickshaw"}
)


class ClassMap:
    """Maps numeric model class IDs to canonical TrafficEye class names."""

    def __init__(self, mapping: dict[int | str, str] | None = None) -> None:
        raw = mapping or DEFAULT_COCO_CLASS_MAP
        self.id_to_name: dict[int, str] = {int(k): str(v) for k, v in raw.items()}

    def resolve(self, class_id: int) -> str | None:
        """Return canonical class name or None if class_id is ignored."""
        return self.id_to_name.get(int(class_id))

    @property
    def target_class_ids(self) -> list[int]:
        """List of integer class IDs passed to model filter."""
        return sorted(self.id_to_name.keys())
