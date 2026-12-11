import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { ZoneEditorCanvas } from './ZoneEditorCanvas';

describe('ZoneEditorCanvas', () => {
  it('allows selecting drawing tools and applying a stop line shape', () => {
    const onChange = vi.fn();
    render(
      <ZoneEditorCanvas
        snapshotUrl="/api/v1/cameras/1/snapshot"
        calibration={{
          stop_line: [],
          red_light_zone: [],
          traffic_light_roi: null,
          count_line: [],
          no_helmet_zone: [],
          lanes: [],
        }}
        onChange={onChange}
      />,
    );

    const canvas = document.querySelector('canvas');
    expect(canvas).not.toBeNull();
    fireEvent.click(canvas!, { clientX: 100, clientY: 200 });
    fireEvent.click(canvas!, { clientX: 400, clientY: 200 });

    const applyBtn = screen.getByRole('button', { name: 'Apply Shape' });
    fireEvent.click(applyBtn);
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange.mock.calls[0][0].stop_line).toHaveLength(2);
  });
});
