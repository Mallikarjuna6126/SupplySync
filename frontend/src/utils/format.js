export function formatCurrency(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return '—';
  }
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    maximumFractionDigits: 2,
  }).format(Number(value));
}

export function formatNumber(value, decimals = 0) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return '—';
  }
  return Number(value).toLocaleString('en-US', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}

export function formatPct(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return '—';
  }
  return `${Number(value).toFixed(1)}%`;
}

export function formatTimestamp(iso) {
  if (!iso) return '—';
  try {
    return new Date(iso).toLocaleTimeString([], {
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
    });
  } catch {
    return iso;
  }
}

export function getStatusBadgeClasses(status) {
  switch (status) {
    case 'ACCEPTED':
    case 'AGREED':
    case 'ACTIVE':
    case 'COMPLETED':
    case 'REPLANNED':
    case 'OPTIMAL':
    case 'ok':
      return 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30';
    case 'COUNTEROFFERED':
    case 'NEGOTIATING':
    case 'PROPOSED':
    case 'IN_PROGRESS':
      return 'bg-cyan-500/15 text-cyan-300 border-cyan-500/30';
    case 'AFFECTED':
    case 'SHOCK_APPLIED':
    case 'FALLBACK':
    case 'FALLBACK_AGREED':
    case 'COMPLETED_WITH_FALLBACK':
    case 'REPLANNED_WITH_FALLBACK':
      return 'bg-amber-500/15 text-amber-300 border-amber-500/30';
    case 'REJECTED':
    case 'FAILED':
    case 'NO_TRADE':
    case 'EXPIRED':
      return 'bg-rose-500/15 text-rose-300 border-rose-500/30';
    case 'SUPERSEDED':
      return 'bg-slate-600/25 text-slate-300 border-slate-500/30';
    default:
      return 'bg-slate-700/40 text-slate-300 border-slate-600/40';
  }
}
