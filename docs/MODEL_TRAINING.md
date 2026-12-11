# Model Training & Evaluation Guide

TrafficEye AI ships with automatic downloading for official Ultralytics COCO `yolo11` weights (`person`, `bicycle`, `car`, `motorcycle`, `bus`, `truck`, `traffic light`). For production accuracy on **Indian licence plates** and **helmet / no-helmet riders**, train custom YOLO11 detectors using the scripts in `ai_engine/training/`.

## 1. Recommended Public Datasets
Download datasets under their respective licenses from Roboflow Universe or Kaggle:
- **Indian Licence Plates**:
  - Roboflow Universe: *Indian License Plate Detection* (YOLO format, 1 class `license_plate`)
  - Kaggle: *Indian Vehicle Number Plate Dataset* (VOC XML / YOLO)
- **Helmet / No-Helmet**:
  - Roboflow Universe: *Helmet and No-Helmet Motorcycle Rider Detection* (classes: `helmet`, `no_helmet`, `rider`)
  - Kaggle: *Bike Helmet Detection* (Pascal VOC XML)

## 2. Dataset Preparation (`dataset_prep.py`)
Convert Pascal VOC XML or COCO JSON annotations and split into `train / val / test`:
```bash
python -m ai_engine.training.dataset_prep coco2yolo \
  --json raw_data/annotations.json \
  --images raw_data/images \
  --out datasets/prepared

python -m ai_engine.training.dataset_prep split \
  --source datasets/prepared \
  --dest datasets/indian_plates \
  --train-ratio 0.8 --val-ratio 0.15
```
Verify paths in `ai_engine/training/data_plate.yaml` and `ai_engine/training/data_helmet.yaml`.

## 3. Training & ONNX Export
Train the Indian licence plate detector (horizontal flip disabled to preserve plate legibility):
```bash
python -m ai_engine.training.train_plate \
  --data ai_engine/training/data_plate.yaml \
  --model yolo11n.pt \
  --epochs 60 --imgsz 640 --batch 16 --device 0 --export-onnx
```
Train the helmet / no-helmet detector:
```bash
python -m ai_engine.training.train_helmet \
  --data ai_engine/training/data_helmet.yaml \
  --model yolo11n.pt \
  --epochs 60 --imgsz 640 --batch 16 --device 0 --export-onnx
```

## 4. Evaluation (`eval_models.py`)
Report detector mAP:
```bash
python -m ai_engine.training.eval_models detector \
  --weights runs/plate/plate_yolo11/weights/best.pt \
  --data ai_engine/training/data_plate.yaml
```
Evaluate OCR exact-match & character accuracy on a CSV manifest (`image_path,ground_truth`):
```bash
python -m ai_engine.training.eval_models ocr --manifest data/ocr_test.csv --country IN
```

## 5. Plugging Trained Weights into `.env`
Copy `best.pt` (or `best.onnx`) into `ai_engine/weights/` and update `.env`:
```env
YOLO_PLATE_WEIGHTS=ai_engine/weights/plate_yolo11n.pt
YOLO_HELMET_WEIGHTS=ai_engine/weights/helmet_yolo11n.pt
```
