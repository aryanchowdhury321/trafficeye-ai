import { type MouseEvent, useEffect, useRef, useState } from 'react';
import { Redo2, RotateCcw, Undo2 } from 'lucide-react';
import { useAuthorizedBlobUrl } from '../common/AuthMedia';
import type { CameraCalibration } from '../../types/domain';

type ToolKind =
  | 'stop_line'
  | 'red_light_zone'
  | 'lane'
  | 'traffic_light_roi'
  | 'no_helmet_zone'
  | 'count_line';

interface ZoneEditorCanvasProps {
  snapshotUrl: string;
  calibration: CameraCalibration;
  onChange: (cal: CameraCalibration) => void;
}

const LOGICAL_W = 1280;
const LOGICAL_H = 720;

export function ZoneEditorCanvas({ snapshotUrl, calibration, onChange }: ZoneEditorCanvasProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const { blobUrl } = useAuthorizedBlobUrl(snapshotUrl);
  const [bgImg, setBgImg] = useState<HTMLImageElement | null>(null);
  const [tool, setTool] = useState<ToolKind>('stop_line');
  const [showOverlay, setShowOverlay] = useState(true);
  const [draftPoints, setDraftPoints] = useState<[number, number][]>([]);
  const [roiStart, setRoiStart] = useState<[number, number] | null>(null);
  const [laneDir, setLaneDir] = useState<[number, number]>([0, 1]);
  const [laneName, setLaneName] = useState('Lane 1');
  const [undoStack, setUndoStack] = useState<CameraCalibration[]>([]);
  const [redoStack, setRedoStack] = useState<CameraCalibration[]>([]);

  useEffect(() => {
    if (!blobUrl) {
      setBgImg(null);
      return;
    }
    const img = new Image();
    img.onload = () => setBgImg(img);
    img.src = blobUrl;
  }, [blobUrl]);

  const commitCalibration = (next: CameraCalibration) => {
    setUndoStack((s) => [...s.slice(-20), calibration]);
    setRedoStack([]);
    onChange(next);
  };

  const handleUndo = () => {
    const prev = undoStack[undoStack.length - 1];
    if (!prev) return;
    setUndoStack((s) => s.slice(0, -1));
    setRedoStack((r) => [...r, calibration]);
    onChange(prev);
  };

  const handleRedo = () => {
    const next = redoStack[redoStack.length - 1];
    if (!next) return;
    setRedoStack((r) => r.slice(0, -1));
    setUndoStack((u) => [...u, calibration]);
    onChange(next);
  };

  const toCanvasCoords = (e: MouseEvent<HTMLCanvasElement>): [number, number] => {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = Math.round(((e.clientX - rect.left) / rect.width) * LOGICAL_W);
    const y = Math.round(((e.clientY - rect.top) / rect.height) * LOGICAL_H);
    return [Math.max(0, Math.min(LOGICAL_W, x)), Math.max(0, Math.min(LOGICAL_H, y))];
  };

  const handleCanvasClick = (e: MouseEvent<HTMLCanvasElement>) => {
    const pt = toCanvasCoords(e);
    if (tool === 'traffic_light_roi') {
      if (!roiStart) {
        setRoiStart(pt);
      } else {
        const x1 = Math.min(roiStart[0], pt[0]);
        const y1 = Math.min(roiStart[1], pt[1]);
        const x2 = Math.max(roiStart[0], pt[0]);
        const y2 = Math.max(roiStart[1], pt[1]);
        setRoiStart(null);
        commitCalibration({ ...calibration, traffic_light_roi: [x1, y1, x2, y2] });
      }
      return;
    }
    setDraftPoints((pts) => [...pts, pt]);
  };

  const finishShape = () => {
    if (draftPoints.length < 2) return;
    if (tool === 'stop_line') {
      commitCalibration({ ...calibration, stop_line: draftPoints });
    } else if (tool === 'count_line') {
      commitCalibration({ ...calibration, count_line: draftPoints });
    } else if (tool === 'red_light_zone' && draftPoints.length >= 3) {
      commitCalibration({ ...calibration, red_light_zone: draftPoints });
    } else if (tool === 'no_helmet_zone' && draftPoints.length >= 3) {
      commitCalibration({ ...calibration, no_helmet_zone: draftPoints });
    } else if (tool === 'lane' && draftPoints.length >= 3) {
      commitCalibration({
        ...calibration,
        lanes: [
          ...calibration.lanes,
          { name: laneName, polygon: draftPoints, allowed_direction: laneDir },
        ],
      });
    }
    setDraftPoints([]);
  };

  const clearCurrentTool = () => {
    setDraftPoints([]);
    setRoiStart(null);
    if (tool === 'stop_line') commitCalibration({ ...calibration, stop_line: [] });
    if (tool === 'count_line') commitCalibration({ ...calibration, count_line: [] });
    if (tool === 'red_light_zone') commitCalibration({ ...calibration, red_light_zone: [] });
    if (tool === 'no_helmet_zone') commitCalibration({ ...calibration, no_helmet_zone: [] });
    if (tool === 'traffic_light_roi') commitCalibration({ ...calibration, traffic_light_roi: null });
    if (tool === 'lane') commitCalibration({ ...calibration, lanes: [] });
  };

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    ctx.clearRect(0, 0, LOGICAL_W, LOGICAL_H);
    if (bgImg) {
      ctx.drawImage(bgImg, 0, 0, LOGICAL_W, LOGICAL_H);
    } else {
      ctx.fillStyle = '#0f172a';
      ctx.fillRect(0, 0, LOGICAL_W, LOGICAL_H);
      ctx.strokeStyle = 'rgba(148,163,184,0.15)';
      for (let x = 0; x <= LOGICAL_W; x += 80) {
        ctx.beginPath();
        ctx.moveTo(x, 0);
        ctx.lineTo(x, LOGICAL_H);
        ctx.stroke();
      }
      for (let y = 0; y <= LOGICAL_H; y += 80) {
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(LOGICAL_W, y);
        ctx.stroke();
      }
    }

    if (!showOverlay) return;

    const drawPoly = (pts: [number, number][], stroke: string, fill?: string) => {
      if (pts.length < 2) return;
      ctx.beginPath();
      ctx.moveTo(pts[0][0], pts[0][1]);
      for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i][0], pts[i][1]);
      if (fill && pts.length >= 3) {
        ctx.closePath();
        ctx.fillStyle = fill;
        ctx.fill();
      }
      ctx.strokeStyle = stroke;
      ctx.lineWidth = 3;
      ctx.stroke();
    };

    drawPoly(calibration.red_light_zone, '#ef4444', 'rgba(239,68,68,0.20)');
    drawPoly(calibration.no_helmet_zone, '#a855f7', 'rgba(168,85,247,0.16)');
    drawPoly(calibration.stop_line, '#dc2626');
    drawPoly(calibration.count_line, '#f59e0b');

    if (calibration.traffic_light_roi?.length === 4) {
      const [x1, y1, x2, y2] = calibration.traffic_light_roi;
      ctx.strokeStyle = '#eab308';
      ctx.lineWidth = 3;
      ctx.strokeRect(x1, y1, x2 - x1, y2 - y1);
    }

    for (const lane of calibration.lanes) {
      drawPoly(lane.polygon, '#22c55e', 'rgba(34,197,94,0.15)');
      if (lane.polygon.length >= 3) {
        const cx = lane.polygon.reduce((s, p) => s + p[0], 0) / lane.polygon.length;
        const cy = lane.polygon.reduce((s, p) => s + p[1], 0) / lane.polygon.length;
        const [dx, dy] = lane.allowed_direction;
        const mag = Math.hypot(dx, dy) || 1;
        const ex = cx + (dx / mag) * 50;
        const ey = cy + (dy / mag) * 50;
        ctx.beginPath();
        ctx.moveTo(cx, cy);
        ctx.lineTo(ex, ey);
        ctx.strokeStyle = '#4ade80';
        ctx.lineWidth = 3;
        ctx.stroke();
        ctx.beginPath();
        ctx.arc(ex, ey, 5, 0, Math.PI * 2);
        ctx.fillStyle = '#4ade80';
        ctx.fill();
      }
    }

    if (draftPoints.length > 0) {
      drawPoly(draftPoints, '#38bdf8');
      for (const [px, py] of draftPoints) {
        ctx.beginPath();
        ctx.arc(px, py, 5, 0, Math.PI * 2);
        ctx.fillStyle = '#38bdf8';
        ctx.fill();
      }
    }
    if (roiStart) {
      ctx.beginPath();
      ctx.arc(roiStart[0], roiStart[1], 6, 0, Math.PI * 2);
      ctx.fillStyle = '#eab308';
      ctx.fill();
    }
  }, [bgImg, calibration, draftPoints, roiStart, showOverlay]);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        {(
          [
            ['stop_line', 'Stop Line'],
            ['red_light_zone', 'Red-Light Zone'],
            ['lane', 'Lane + Direction'],
            ['traffic_light_roi', 'Signal ROI Box'],
            ['count_line', 'Count Line'],
            ['no_helmet_zone', 'Helmet Zone'],
          ] as Array<[ToolKind, string]>
        ).map(([k, label]) => (
          <button
            key={k}
            type="button"
            onClick={() => {
              setTool(k);
              setDraftPoints([]);
              setRoiStart(null);
            }}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium ${
              tool === k
                ? 'bg-blue-600 text-white'
                : 'bg-slate-200 dark:bg-slate-800 text-slate-700 dark:text-slate-300'
            }`}
          >
            {label}
          </button>
        ))}

        <div className="ml-auto flex items-center gap-1.5">
          <button
            type="button"
            onClick={handleUndo}
            disabled={undoStack.length === 0}
            className="p-1.5 rounded border border-slate-700 disabled:opacity-40"
            title="Undo"
          >
            <Undo2 className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={handleRedo}
            disabled={redoStack.length === 0}
            className="p-1.5 rounded border border-slate-700 disabled:opacity-40"
            title="Redo"
          >
            <Redo2 className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={clearCurrentTool}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded border border-rose-500/40 text-rose-400 text-xs"
          >
            <RotateCcw className="h-3.5 w-3.5" /> Clear Layer
          </button>
          <label className="flex items-center gap-1.5 text-xs ml-2">
            <input
              type="checkbox"
              checked={showOverlay}
              onChange={(e) => setShowOverlay(e.target.checked)}
            />
            Preview
          </label>
        </div>
      </div>

      {tool === 'lane' && (
        <div className="flex flex-wrap items-center gap-3 text-xs bg-slate-100 dark:bg-slate-900 p-2.5 rounded-lg border border-slate-200 dark:border-slate-800">
          <input
            value={laneName}
            onChange={(e) => setLaneName(e.target.value)}
            placeholder="Lane Name"
            className="px-2.5 py-1 rounded border border-slate-700 bg-transparent"
          />
          <span>Allowed Direction:</span>
          {(
            [
              ['Down (+Y)', [0, 1]],
              ['Up (-Y)', [0, -1]],
              ['Right (+X)', [1, 0]],
              ['Left (-X)', [-1, 0]],
            ] as Array<[string, [number, number]]>
          ).map(([lbl, vec]) => (
            <button
              key={lbl}
              type="button"
              onClick={() => setLaneDir(vec)}
              className={`px-2 py-1 rounded ${
                laneDir[0] === vec[0] && laneDir[1] === vec[1]
                  ? 'bg-emerald-600 text-white'
                  : 'bg-slate-800 text-slate-300'
              }`}
            >
              {lbl}
            </button>
          ))}
        </div>
      )}

      <div className="relative rounded-xl overflow-hidden border border-slate-700 bg-slate-950">
        <canvas
          ref={canvasRef}
          width={LOGICAL_W}
          height={LOGICAL_H}
          onClick={handleCanvasClick}
          className="w-full h-auto cursor-crosshair block"
        />
      </div>

      <div className="flex items-center justify-between text-xs text-slate-400">
        <span>
          {tool === 'traffic_light_roi'
            ? roiStart
              ? 'Click opposite corner to complete Signal ROI box'
              : 'Click top-left corner of traffic light ROI'
            : `Click canvas points (${draftPoints.length} placed), then click "Apply Shape"`}
        </span>
        {draftPoints.length >= 2 && (
          <button
            type="button"
            onClick={finishShape}
            className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-semibold"
          >
            Apply Shape
          </button>
        )}
      </div>
    </div>
  );
}
