import React from 'react';
import {
  Activity,
  AlertTriangle,
  Box,
  CheckCircle2,
  DollarSign,
  Scale,
  Users,
} from 'lucide-react';
import { formatCurrency, formatNumber, formatPct } from '../utils/format';

export function OverviewCards({ simState }) {
  const overview = simState?.overview;
  const metrics = simState?.latest_metrics;
  const initialMetrics = simState?.initial_metrics;

  const cards = [
    {
      label: 'Active Agents',
      value: simState ? simState.active_agents_count : '3',
      sub: simState ? `Version v${simState.current_version}` : 'Supplier · Mfg · Retailer',
      icon: Users,
      accent: 'text-cyan-400',
    },
    {
      label: 'Supplier Stock',
      value: overview
        ? `${formatNumber(overview.current_supplier_stock)} / ${formatNumber(
            overview.initial_supplier_stock
          )}`
        : '—',
      sub:
        simState?.shock_applied && overview
          ? `Shock: -${overview.initial_supplier_stock - overview.current_supplier_stock} units`
          : 'Current / Initial units',
      icon: Box,
      accent: simState?.shock_applied ? 'text-rose-400' : 'text-emerald-400',
    },
    {
      label: 'Fulfillment',
      value: metrics ? formatPct(metrics.fulfillment_percentage) : '—',
      sub: metrics
        ? `${metrics.total_fulfilled_demand} / ${metrics.total_requested_demand} units`
        : 'Awaiting negotiation',
      icon: CheckCircle2,
      accent:
        metrics && metrics.fulfillment_percentage < 80
          ? 'text-amber-400'
          : 'text-emerald-400',
    },
    {
      label: 'Unmet Demand',
      value: metrics ? formatNumber(metrics.unmet_demand) : '—',
      sub:
        initialMetrics && metrics && initialMetrics.unmet_demand !== metrics.unmet_demand
          ? `Was ${initialMetrics.unmet_demand} pre-shock`
          : 'Shortfall units',
      icon: AlertTriangle,
      accent: metrics && metrics.unmet_demand > 0 ? 'text-rose-400' : 'text-slate-400',
    },
    {
      label: 'Operating Cost',
      value: metrics ? formatCurrency(metrics.total_operating_cost) : '—',
      sub: 'Excludes internal transfers',
      icon: DollarSign,
      accent: 'text-sky-400',
    },
    {
      label: "Jain's Fairness",
      value: metrics ? formatPct(metrics.fairness_percentage) : '—',
      sub: 'Across 3 customer segments',
      icon: Scale,
      accent: 'text-violet-400',
    },
  ];

  return (
    <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3.5">
      {cards.map((c) => {
        const Icon = c.icon;
        return (
          <div key={c.label} className="panel-card p-4 flex flex-col justify-between">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-medium text-slate-400">{c.label}</span>
              <Icon className={`w-4 h-4 ${c.accent}`} />
            </div>
            <div className="mt-2 text-xl font-bold font-mono text-white tracking-tight">
              {c.value}
            </div>
            <div className="mt-1 text-[11px] text-slate-400 truncate">{c.sub}</div>
          </div>
        );
      })}
    </div>
  );
}
