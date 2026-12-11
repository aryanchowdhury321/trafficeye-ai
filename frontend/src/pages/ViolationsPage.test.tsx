import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { ViolationsPage } from './ViolationsPage';

vi.mock('../api/cameras', () => ({
  listCamerasApi: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, page_size: 50 }),
}));
vi.mock('../api/violations', () => ({
  listViolationsApi: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 }),
  bulkReviewViolationsApi: vi.fn().mockResolvedValue({ message: 'ok' }),
}));

describe('ViolationsPage', () => {
  it('renders filters for plate, camera, type, and status', () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <ViolationsPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(screen.getByPlaceholderText(/Search plate/i)).toBeInTheDocument();
    expect(screen.getByLabelText('Filter by camera')).toBeInTheDocument();
    expect(screen.getByLabelText('Filter by violation type')).toBeInTheDocument();
    expect(screen.getByLabelText('Filter by status')).toBeInTheDocument();
  });
});
