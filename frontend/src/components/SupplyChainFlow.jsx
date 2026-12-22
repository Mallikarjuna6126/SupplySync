import React from 'react';
import { ArrowRight, Factory, ShoppingBag, Truck, Users, AlertTriangle } from 'lucide-react';
import { formatCurrency } from '../utils/format';
import { StatusBadge } from './StatusBadge';

function ContractLink({ label, original, revised }) {
  const latest = revised || original;
  const isAffected = latest?.status === 'AFFECTED';
  const isNoTrade = latest?.status === 'NO_TRADE';
  const isRevised = Boolean(revised);

  const lineClass = isNoTrade
    ? 'border-rose-500/70 bg-rose-950/30'
    : isAffected
    ? 'border-amber-500/70 bg-amber-950/30'
    : isRevised
    ? 'border-cyan-500/60 bg-cyan-950/20'
    : 'border-slate-700 bg-navy-950/60';

  return (
    <div className={`rounded-xl border p-3 flex flex-col justify-center min-w-[180px] ${lineClass}`}>
      <div className="flex items-center justify-between gap-1 text-[11px] font-semibold text-slate-300 uppercase tracking-wider">
        <span>{label}</span>
        <ArrowRight className={`w-3.5 h-3.5 ${isAffected ? 'text-amber-400' : 'text-cyan-400'}`} />
      </div>

      {!original && !revised ? (
        <div className="text-xs text-slate-500 mt-2">No agreement yet</div>
      ) : (
        <div className="mt-2 space-y-2">
          {original && (
            <div
              className={`rounded-lg px-2.5 py-1.5 text-xs border ${
                isRevised
                  ? 'bg-slate-900/60 border-slate-700/70 text-slate-400'
                  : 'bg-navy-900/90 border-slate-700 text-slate-200'
              }`}
            >
              <div className="flex items-center justify-between gap-1">
                <span className="text-[10px] uppercase tracking-wide text-slate-400">
                  Original v{original.version}
                </span>
                <StatusBadge status={original.status} className="text-[10px] px-1.5 py-0" />
              </div>
              <div className={`mt-1 font-mono ${isRevised ? 'line-through opacity-75' : ''}`}>
                {original.agreed_quantity} u ·{' '}
                {original.agreed_unit_price != null
                  ? formatCurrency(original.agreed_unit_price)
                  : 'NO TRADE'}
                {original.delivery_period != null ? ` · ${original.delivery_period}d` : ''}
              </div>
            </div>
          )}

          {revised && (
            <div className="rounded-lg px-2.5 py-1.5 text-xs border bg-navy-900 border-cyan-500/40 text-white">
              <div className="flex items-center justify-between gap-1">
                <span className="text-[10px] uppercase tracking-wide text-cyan-300">
                  Revised v{revised.version}
                </span>
                <StatusBadge status={revised.status} className="text-[10px] px-1.5 py-0" />
              </div>
              <div className="mt-1 font-mono font-semibold">
                {revised.agreed_quantity} u ·{' '}
                {revised.agreed_unit_price != null
                  ? formatCurrency(revised.agreed_unit_price)
                  : 'NO TRADE'}
                {revised.delivery_period != null ? ` · ${revised.delivery_period}d` : ''}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export function SupplyChainFlow({ simState }) {
  const overview = simState?.overview;
  const origUp = simState?.original_agreements?.find((a) => a.stage === 'UPSTREAM');
  const origDown = simState?.original_agreements?.find((a) => a.stage === 'DOWNSTREAM');
  const revUp = [...(simState?.revised_agreements || [])]
    .reverse()
    .find((a) => a.stage === 'UPSTREAM');
  const revDown = [...(simState?.revised_agreements || [])]
    .reverse()
    .find((a) => a.stage === 'DOWNSTREAM');
  const metrics = simState?.latest_metrics;

  const supplierShocked = Boolean(simState?.shock_applied);

  return (
    <section className="panel-card p-5">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
        <div>
          <h2 className="text-base font-semibold text-white">
            Live Supply Chain Flow &amp; Agreement Lineage
          </h2>
          <p className="text-xs text-slate-400">
            Driven by backend contract state. Original agreements are preserved alongside revised shock agreements.
          </p>
        </div>
        {supplierShocked && (
          <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-rose-500/15 border border-rose-500/40 text-xs font-medium text-rose-300">
            <AlertTriangle className="w-3.5 h-3.5" />
            Supply Disruption Active
          </div>
        )}
      </div>

      <div className="overflow-x-auto pb-2">
        <div className="min-w-[880px] grid grid-cols-[1fr_1.1fr_1fr_1.1fr_1fr_0.9fr] items-stretch gap-3">
          {/* Supplier Node */}
          <div
            className={`rounded-xl border p-4 flex flex-col justify-between ${
              supplierShocked
                ? 'bg-rose-950/25 border-rose-500/60'
                : 'bg-navy-800/80 border-slate-700'
            }`}
          >
            <div className="flex items-center gap-2 text-sm font-semibold text-white">
              <Truck className={`w-4 h-4 ${supplierShocked ? 'text-rose-400' : 'text-emerald-400'}`} />
              Supplier
            </div>
            <div className="mt-3 space-y-1 text-xs font-mono">
              <div className="text-slate-400">
                Initial: <span className="text-slate-200">{overview?.initial_supplier_stock ?? '—'} u</span>
              </div>
              <div className="text-slate-400">
                Available:{' '}
                <span className={supplierShocked ? 'text-rose-300 font-bold' : 'text-emerald-300 font-bold'}>
                  {overview?.current_supplier_stock ?? '—'} u
                </span>
              </div>
            </div>
            <div className="mt-3">
              <StatusBadge
                status={
                  simState?.agents?.find((a) => a.role === 'SUPPLIER')?.status || 'IDLE'
                }
              />
            </div>
          </div>

          <ContractLink label="Stage A" original={origUp} revised={revUp} />

          {/* Manufacturer Node */}
          <div className="rounded-xl border border-slate-700 bg-navy-800/80 p-4 flex flex-col justify-between">
            <div className="flex items-center gap-2 text-sm font-semibold text-white">
              <Factory className="w-4 h-4 text-cyan-400" />
              Manufacturer
            </div>
            <div className="mt-3 space-y-1 text-xs font-mono">
              <div className="text-slate-400">
                Capacity: <span className="text-slate-200">{overview?.manufacturer_capacity ?? '—'} u</span>
              </div>
              <div className="text-slate-400">
                Raw Req: <span className="text-slate-200">{overview?.manufacturer_requirement ?? '—'} u</span>
              </div>
              <div className="text-slate-400">
                Secured:{' '}
                <span className="text-cyan-300 font-bold">
                  {(revUp || origUp)?.agreed_quantity ?? 0} u
                </span>
              </div>
            </div>
            <div className="mt-3">
              <StatusBadge
                status={
                  simState?.agents?.find((a) => a.role === 'MANUFACTURER')?.status || 'IDLE'
                }
              />
            </div>
          </div>

          <ContractLink label="Stage B" original={origDown} revised={revDown} />

          {/* Retailer Node */}
          <div className="rounded-xl border border-slate-700 bg-navy-800/80 p-4 flex flex-col justify-between">
            <div className="flex items-center gap-2 text-sm font-semibold text-white">
              <ShoppingBag className="w-4 h-4 text-violet-400" />
              Retailer
            </div>
            <div className="mt-3 space-y-1 text-xs font-mono">
              <div className="text-slate-400">
                Demand: <span className="text-slate-200">{overview?.total_retailer_demand ?? '—'} u</span>
              </div>
              <div className="text-slate-400">
                Received:{' '}
                <span className="text-violet-300 font-bold">
                  {metrics?.total_fulfilled_demand ?? 0} u
                </span>
              </div>
              <div className="text-slate-400">
                Unmet:{' '}
                <span
                  className={
                    (metrics?.unmet_demand ?? 0) > 0
                      ? 'text-rose-300 font-bold'
                      : 'text-emerald-300'
                  }
                >
                  {metrics?.unmet_demand ?? 0} u
                </span>
              </div>
            </div>
            <div className="mt-3">
              <StatusBadge
                status={
                  simState?.agents?.find((a) => a.role === 'RETAILER')?.status || 'IDLE'
                }
              />
            </div>
          </div>

          {/* Customer Segments Node */}
          <div className="rounded-xl border border-slate-700 bg-navy-800/50 p-3.5 flex flex-col justify-between">
            <div className="flex items-center gap-1.5 text-sm font-semibold text-white">
              <Users className="w-4 h-4 text-amber-400" />
              Segments
            </div>
            <div className="mt-2 space-y-1.5 text-[11px] font-mono">
              {(metrics?.segment_allocations || overview?.segments || []).map((seg) => (
                <div key={seg.name} className="flex items-center justify-between gap-2">
                  <span className="capitalize text-slate-300">{seg.name}</span>
                  <span className="text-slate-200">
                    {seg.allocated !== undefined
                      ? `${seg.allocated}/${seg.demand}`
                      : `${seg.demand}u`}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
