# Camera Calibration & Zone Editor Guide

All calibration coordinates are stored in a normalized `1280×720` reference space so rules work consistently regardless of original stream resolution.

## 1. Opening the Zone Editor
1. Navigate to **Cameras** in the dashboard.
2. Click **Configure Zones** on any camera card (`/cameras/{id}/config`).
3. The latest camera snapshot loads automatically on the HTML5 canvas (or a `1280×720` calibration grid if the stream is currently offline).

## 2. Geometry Layers
- **Stop Line (`stop_line`)**: Click 2 or more points across the junction approach line. Direction matters: vehicles crossing from the approach side into the junction during `RED` trigger `RED_LIGHT` violations.
- **Red-Light Zone (`red_light_zone`)**: Click 3+ points outlining the junction box immediately beyond the stop line. Vehicles already inside this box before the signal turns `RED` are automatically exempted.
- **Lane + Direction (`lanes`)**: Select the desired **Allowed Direction** vector (`Down`, `Up`, `Left`, `Right`), name the lane, click 3+ polygon vertices outlining the lane, and click **Apply Shape**. Vehicles moving `> 120°` opposite to this arrow for consecutive frames trigger `WRONG_WAY`.
- **Signal ROI Box (`traffic_light_roi`)**: Click top-left and bottom-right corners around the signal head. Used in `manual_roi` mode and as an anchor in `auto_detect` mode.
- **Count Line (`count_line`)**: Draw a polyline across the roadway to measure bidirectional `In` / `Out` vehicle flow counts.
- **Helmet Zone (`no_helmet_zone`)**: Optional polygon restricting `NO_HELMET` checks to a specific area (defaults to the entire frame if left empty).

## 3. Saving & Rules Tuning
- Use **Undo / Redo / Clear Layer** to refine points, toggle **Preview** to inspect overlays, and click **Save Zones**.
- On the right-hand panel, toggle individual rules (`red_light`, `wrong_way`, `no_helmet`, and extensible `over_speed`, `triple_riding`, `stop_line`) and tune sliders (e.g., Red-Light Grace Period, Wrong-Way Angle Threshold), then click **Save Rules**.
