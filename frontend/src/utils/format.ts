export function formatIST(iso: string | null | undefined): string {
  if (!iso) return '—';
  try {
    return new Intl.DateTimeFormat('en-IN', {
      timeZone: 'Asia/Kolkata',
      year: 'numeric',
      month: 'short',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: false,
    }).format(new Date(iso));
  } catch {
    return iso;
  }
}

export function formatViolationLabel(code: string): string {
  const labels: Record<string, string> = {
    RED_LIGHT: 'Red-Light Jump',
    WRONG_WAY: 'Wrong-Way',
    NO_HELMET: 'No Helmet',
    OVER_SPEED: 'Over-Speed',
    TRIPLE_RIDING: 'Triple Riding',
    STOP_LINE: 'Stop-Line',
  };
  return labels[code] ?? code;
}

export function statusBadgeClass(status: string): string {
  switch (status) {
    case 'confirmed':
    case 'online':
    case 'completed':
      return 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30';
    case 'pending_review':
    case 'processing':
    case 'queued':
      return 'bg-amber-500/15 text-amber-400 border-amber-500/30';
    case 'rejected':
    case 'offline':
    case 'error':
    case 'failed':
      return 'bg-rose-500/15 text-rose-400 border-rose-500/30';
    case 'challan_issued':
      return 'bg-blue-500/15 text-blue-400 border-blue-500/30';
    default:
      return 'bg-slate-500/15 text-slate-400 border-slate-500/30';
  }
}
