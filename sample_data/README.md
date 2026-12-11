# Sample Data Directory

Place local traffic test videos (`.mp4`, `.avi`, `.mkv`, `.mov`) here for offline CLI testing and dashboard upload testing.
Large media files in this folder are ignored by `.gitignore`.

## Quick Test Example
Once Phase 2+ is built, you can run the offline AI pipeline on any video placed here:

```bash
python -m trafficeye.scripts.run_on_video --source sample_data/traffic.mp4 --camera-config ai_engine/trafficeye/config/camera_example.yaml --save-output sample_data/out.mp4 --no-db
```
