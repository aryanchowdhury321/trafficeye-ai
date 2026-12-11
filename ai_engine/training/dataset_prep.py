"""Dataset preparation helpers: VOC XML / COCO JSON -> YOLO format, class remap, and split."""

import argparse
import json
import random
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path


def convert_voc_to_yolo(
    xml_dir: Path,
    images_dir: Path,
    out_dir: Path,
    class_map: dict[str, int],
) -> int:
    """Convert Pascal VOC XML annotations into normalized YOLO .txt label files."""
    labels_out = out_dir / "labels"
    imgs_out = out_dir / "images"
    labels_out.mkdir(parents=True, exist_ok=True)
    imgs_out.mkdir(parents=True, exist_ok=True)

    converted = 0
    for xml_file in sorted(xml_dir.glob("*.xml")):
        tree = ET.parse(xml_file)
        root = tree.getroot()
        filename = root.findtext("filename") or ""
        size_el = root.find("size")
        if size_el is None:
            continue
        w = float(size_el.findtext("width") or 0)
        h = float(size_el.findtext("height") or 0)
        if w <= 0 or h <= 0:
            continue

        lines: list[str] = []
        for obj in root.findall("object"):
            cname = (obj.findtext("name") or "").strip()
            if cname not in class_map:
                continue
            cid = class_map[cname]
            bnd = obj.find("bndbox")
            if bnd is None:
                continue
            xmin = float(bnd.findtext("xmin") or 0)
            ymin = float(bnd.findtext("ymin") or 0)
            xmax = float(bnd.findtext("xmax") or 0)
            ymax = float(bnd.findtext("ymax") or 0)
            xc = ((xmin + xmax) / 2.0) / w
            yc = ((ymin + ymax) / 2.0) / h
            bw = (xmax - xmin) / w
            bh = (ymax - ymin) / h
            lines.append(f"{cid} {xc:.6f} {yc:.6f} {bw:.6f} {bh:.6f}")

        img_src = images_dir / filename
        if not img_src.exists():
            candidates = list(images_dir.glob(f"{xml_file.stem}.*"))
            if not candidates:
                continue
            img_src = candidates[0]

        shutil.copy2(img_src, imgs_out / img_src.name)
        (labels_out / f"{img_src.stem}.txt").write_text("\n".join(lines), encoding="utf-8")
        converted += 1
    return converted


def convert_coco_to_yolo(
    coco_json: Path,
    images_dir: Path,
    out_dir: Path,
    remap: dict[str, int] | None = None,
) -> int:
    """Convert COCO JSON annotations to YOLO format with optional class-name remapping."""
    data = json.loads(coco_json.read_text(encoding="utf-8"))
    cats = {int(c["id"]): str(c["name"]) for c in data.get("categories", [])}
    imgs = {int(im["id"]): im for im in data.get("images", [])}

    ann_by_img: dict[int, list[dict[str, object]]] = {}
    for ann in data.get("annotations", []):
        ann_by_img.setdefault(int(ann["image_id"]), []).append(ann)

    labels_out = out_dir / "labels"
    imgs_out = out_dir / "images"
    labels_out.mkdir(parents=True, exist_ok=True)
    imgs_out.mkdir(parents=True, exist_ok=True)

    sorted_cat_ids = sorted(cats.keys())
    default_idx = {cid: idx for idx, cid in enumerate(sorted_cat_ids)}

    converted = 0
    for img_id, im in imgs.items():
        fname = str(im["file_name"])
        w = float(im["width"])
        h = float(im["height"])
        src_img = images_dir / fname
        if not src_img.exists() or w <= 0 or h <= 0:
            continue

        lines: list[str] = []
        for ann in ann_by_img.get(img_id, []):
            raw_cat_id = int(ann["category_id"])  # type: ignore[arg-type]
            cat_name = cats.get(raw_cat_id, "")
            if remap is not None:
                if cat_name not in remap:
                    continue
                target_id = remap[cat_name]
            else:
                target_id = default_idx[raw_cat_id]
            bx, by, bw, bh = [float(v) for v in ann["bbox"]]  # type: ignore[attr-defined]
            xc = (bx + bw / 2.0) / w
            yc = (by + bh / 2.0) / h
            lines.append(f"{target_id} {xc:.6f} {yc:.6f} {bw / w:.6f} {bh / h:.6f}")

        shutil.copy2(src_img, imgs_out / src_img.name)
        (labels_out / f"{src_img.stem}.txt").write_text("\n".join(lines), encoding="utf-8")
        converted += 1
    return converted


def split_yolo_dataset(
    source_dir: Path,
    dest_dir: Path,
    *,
    train_ratio: float = 0.8,
    val_ratio: float = 0.15,
    seed: int = 42,
) -> dict[str, int]:
    """Split a flat YOLO dataset (images/ + labels/) into train/val/test subfolders."""
    images = sorted((source_dir / "images").glob("*.*"))
    rng = random.Random(seed)
    rng.shuffle(images)

    n = len(images)
    n_train = int(n * train_ratio)
    n_val = int(n * val_ratio)
    splits = {
        "train": images[:n_train],
        "val": images[n_train : n_train + n_val],
        "test": images[n_train + n_val :],
    }

    counts: dict[str, int] = {}
    for split_name, files in splits.items():
        img_dst = dest_dir / "images" / split_name
        lbl_dst = dest_dir / "labels" / split_name
        img_dst.mkdir(parents=True, exist_ok=True)
        lbl_dst.mkdir(parents=True, exist_ok=True)
        for img_p in files:
            shutil.copy2(img_p, img_dst / img_p.name)
            lbl_src = source_dir / "labels" / f"{img_p.stem}.txt"
            if lbl_src.exists():
                shutil.copy2(lbl_src, lbl_dst / lbl_src.name)
        counts[split_name] = len(files)
    return counts


def main() -> None:
    """CLI entrypoint for dataset conversion and splitting."""
    parser = argparse.ArgumentParser(description="Prepare YOLO training datasets.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_split = sub.add_parser("split", help="Split YOLO images/labels into train/val/test")
    p_split.add_argument("--source", required=True, type=Path)
    p_split.add_argument("--dest", required=True, type=Path)
    p_split.add_argument("--train-ratio", type=float, default=0.8)
    p_split.add_argument("--val-ratio", type=float, default=0.15)

    p_coco = sub.add_parser("coco2yolo", help="Convert COCO JSON to YOLO labels")
    p_coco.add_argument("--json", required=True, type=Path)
    p_coco.add_argument("--images", required=True, type=Path)
    p_coco.add_argument("--out", required=True, type=Path)

    args = parser.parse_args()
    if args.cmd == "split":
        res = split_yolo_dataset(
            args.source, args.dest, train_ratio=args.train_ratio, val_ratio=args.val_ratio
        )
        print(f"Split complete: {res}")
    elif args.cmd == "coco2yolo":
        cnt = convert_coco_to_yolo(args.json, args.images, args.out)
        print(f"Converted {cnt} COCO images to YOLO format")


if __name__ == "__main__":
    main()
