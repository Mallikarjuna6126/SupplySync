import React from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { formatCurrency, formatNumber, formatPct } from '../utils/format';
import { StatusBadge } from './StatusBadge';

const CustomTooltip = ({ active, payload, label }) => {
  if (!active || !payload?.length) return null;
  return (
    <div className="bg-navy-950 border border-slate-700 rounded-lg px-3 py-2 text-xs shadow-xl">
      <div className="font-semibold text-white mb-1">{label}</div>
      {payload.map((entry) => (
        <div key={entry.name} className="flex items-center justify-between gap-4 font-mono">
          <span style={{ color: entry.color }}>{entry.name}</span>
          <span className="text-slate-100">{formatNumber(entry.value, 1)}</span>
        </div>
      ))}
    </div>
  );
};

export function MetricsCharts({ simState, comparison }) {
  const initialM = simState?.initial_metrics;
  const revisedM = comparison?.negotiated_revised;
  const latestM = simState?.latest_metrics;
  const centralized = comparison?.centralized_latest;
  const delta = comparison?.comparison_delta;

  if (!latestM) {
    return (
      <section className="panel-card p-6 text-center text-sm text-slate-400">
        Start a negotiation to generate real backend metrics and SciPy centralized planner comparisons.
      </section>
    );
  }

  // 1. Before-shock vs After-shock comparison
  const shockCompareData = [];
  if (initialM) {
    shockCompareData.push({
      metric: 'Fulfillment %',
      Initial: initialM.fulfillment_percentage,
      Revised: revisedM ? revisedM.fulfillment_percentage : initialM.fulfillment_percentage,
    });
    shockCompareData.push({
      metric: "Fairness %",
      Initial: initialM.fairness_percentage,
      Revised: revisedM ? revisedM.fairness_percentage : initialM.fairness_percentage,
    });
    shockCompareData.push({
      metric: 'Fulfilled Units',
      Initial: initialM.total_fulfilled_demand,
      Revised: revisedM ? revisedM.total_fulfilled_demand : initialM.total_fulfilled_demand,
    });
    shockCompareData.push({
      metric: 'Unmet Units',
      Initial: initialM.unmet_demand,
      Revised: revisedM ? revisedM.unmet_demand : initialM.unmet_demand,
    });
  }

  // 2. Negotiated vs Centralized Planner (quantities & percentages)
  const plannerQtyData = centralized
    ? [
        {
          metric: 'Fulfilled (u)',
          Negotiated: latestM.total_fulfilled_demand,
          Centralized: centralized.total_fulfilled,
        },
        {
          metric: 'Unmet (u)',
          Negotiated: latestM.unmet_demand,
          Centralized: centralized.unmet_demand,
        },
        {
          metric: 'Fulfillment %',
          Negotiated: latestM.fulfillment_percentage,
          Centralized: centralized.fulfillment_percentage,
        },
        {
          metric: 'Fairness %',
          Negotiated: latestM.fairness_percentage,
          Centralized: centralized.fairness_percentage,
        },
      ]
    : [];

  // 3. Operating vs Objective Cost (Negotiated vs Centralized)
  const plannerCostData = centralized
    ? [
        {
          metric: 'Operating Cost ($)',
          Negotiated: latestM.total_operating_cost,
          Centralized: centralized.operating_cost,
        },
        {
          metric: 'Unmet Penalty ($)',
          Negotiated: latestM.unmet_penalty_cost,
          Centralized: centralized.unmet_penalty_cost,
        },
        {
          metric: 'Total Objective ($)',
          Negotiated: latestM.total_objective_cost,
          Centralized: centralized.total_objective_cost,
        },
      ]
    : [];

  // 4. Customer Segment Fulfillment (Negotiated vs LP)
  const segmentData = (latestM.segment_allocations || []).map((seg) => {
    const lpSeg = centralized?.segment_allocations?.find((s) => s.name === seg.name);
    return {
      segment: seg.name.charAt(0).toUpperCase() + seg.name.slice(1),
      Negotiated: seg.allocated,
      Centralized: lpSeg ? lpSeg.allocated : 0,
      Unmet: seg.unmet,
    };
  });

  return (
    <section className="space-y-4">
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Chart 1: Before vs After Shock */}
        <div className="panel-card p-5">
          <div className="mb-3">
            <h3 className="text-sm font-semibold text-white">
              {revisedM ? 'Before Shock vs. After Shock' : 'Initial Outcome Snapshot'}
            </h3>
            <p className="text-xs text-slate-400">
              Compares preserved pre-shock agreements against dynamically replanned results.
            </p>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={shockCompareData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="metric" stroke="#94a3b8" fontSize={11} />
                <YAxis stroke="#94a3b8" fontSize={11} />
                <Tooltip content={<CustomTooltip />} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="Initial" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                <Bar dataKey="Revised" fill="#f59e0b" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Chart 2: Negotiated vs Centralized Planner (Units & Rates) */}
        <div className="panel-card p-5">
          <div className="flex items-start justify-between gap-2 mb-3">
            <div>
              <h3 className="text-sm font-semibold text-white">
                Negotiated vs. Centralized LP Planner
              </h3>
              <p className="text-xs text-slate-400">
                Independent <code className="text-cyan-300">scipy.optimize.linprog</code> (HiGHS) baseline on identical inputs.
              </p>
            </div>
            {centralized && <StatusBadge status={centralized.solver_status} />}
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={plannerQtyData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="metric" stroke="#94a3b8" fontSize={11} />
                <YAxis stroke="#94a3b8" fontSize={11} />
                <Tooltip content={<CustomTooltip />} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="Negotiated" fill="#10b981" radius={[4, 4, 0, 0]} />
                <Bar dataKey="Centralized" fill="#8b5cf6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Chart 3: Customer Segment Allocation */}
        <div className="panel-card p-5">
          <div className="mb-3">
            <h3 className="text-sm font-semibold text-white">
              Customer Segment Fulfillment
            </h3>
            <p className="text-xs text-slate-400">
              Weighted max-min priority allocation vs. penalty-minimizing LP allocation.
            </p>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={segmentData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="segment" stroke="#94a3b8" fontSize={11} />
                <YAxis stroke="#94a3b8" fontSize={11} />
                <Tooltip content={<CustomTooltip />} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="Negotiated" fill="#06b6d4" radius={[4, 4, 0, 0]} />
                <Bar dataKey="Centralized" fill="#8b5cf6" radius={[4, 4, 0, 0]} />
                <Bar dataKey="Unmet" fill="#f43f5e" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Chart 4: Economic Costs vs Penalties */}
        <div className="panel-card p-5">
          <div className="mb-3">
            <h3 className="text-sm font-semibold text-white">
              Economic Cost &amp; Unmet Penalty Comparison
            </h3>
            <p className="text-xs text-slate-400">
              Internal transfer payments are shown separately below and excluded from operating cost.
            </p>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={plannerCostData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="metric" stroke="#94a3b8" fontSize={11} />
                <YAxis stroke="#94a3b8" fontSize={11} />
                <Tooltip content={<CustomTooltip />} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="Negotiated" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                <Bar dataKey="Centralized" fill="#a78bfa" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Transparent Financial & Evaluation Summary Table */}
      <div className="panel-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <h3 className="text-sm font-semibold text-white">
            Evaluation Metrics &amp; Centralized Baseline Breakdown
          </h3>
          {centralized && (
            <span className="text-xs font-mono text-slate-400">
              LP solve time: {centralized.computation_time_ms} ms
            </span>
          )}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
          <div className="rounded-lg bg-navy-950/70 border border-slate-800 p-3.5 space-y-2">
            <div className="font-semibold text-slate-200 uppercase tracking-wider text-[11px]">
              Transfer Payments (Internal)
            </div>
            <div className="flex justify-between font-mono">
              <span className="text-slate-400">Supplier → Mfg</span>
              <span className="text-white">
                {formatCurrency(latestM.supplier_to_manufacturer_payment)}
              </span>
            </div>
            <div className="flex justify-between font-mono">
              <span className="text-slate-400">Mfg → Retailer</span>
              <span className="text-white">
                {formatCurrency(latestM.manufacturer_to_retailer_contract_value)}
              </span>
            </div>
            <div className="border-t border-slate-800 pt-2 text-[11px] text-slate-500">
              Not double-counted in supply-chain economic operating cost.
            </div>
          </div>

          <div className="rounded-lg bg-navy-950/70 border border-slate-800 p-3.5 space-y-2">
            <div className="font-semibold text-slate-200 uppercase tracking-wider text-[11px]">
              Negotiation Activity
            </div>
            <div className="grid grid-cols-2 gap-x-4 gap-y-1.5 font-mono">
              <div className="flex justify-between">
                <span className="text-slate-400">Rounds</span>
                <span className="text-white">{latestM.negotiation_rounds}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Offers</span>
                <span className="text-white">{latestM.total_offers}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Accepted</span>
                <span className="text-emerald-300">{latestM.accepted_offers}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Rejected</span>
                <span className="text-rose-300">{latestM.rejected_offers}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Counters</span>
                <span className="text-cyan-300">{latestM.counteroffers}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Fallbacks</span>
                <span className="text-amber-300">{latestM.fallback_allocations}</span>
              </div>
            </div>
          </div>

          <div className="rounded-lg bg-navy-950/70 border border-slate-800 p-3.5 space-y-2">
            <div className="font-semibold text-slate-200 uppercase tracking-wider text-[11px]">
              Delta (Negotiated − Centralized)
            </div>
            {delta ? (
              <div className="space-y-1.5 font-mono">
                <div className="flex justify-between">
                  <span className="text-slate-400">Fulfillment</span>
                  <span className="text-white">
                    {delta.fulfillment_diff_pct > 0 ? '+' : ''}
                    {formatPct(delta.fulfillment_diff_pct)}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-400">Operating Cost</span>
                  <span className="text-white">
                    {delta.operating_cost_diff > 0 ? '+' : ''}
                    {formatCurrency(delta.operating_cost_diff)}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-400">Fairness Index</span>
                  <span className="text-emerald-300">
                    {delta.fairness_diff_pct > 0 ? '+' : ''}
                    {formatPct(delta.fairness_diff_pct)}
                  </span>
                </div>
              </div>
            ) : (
              <div className="text-slate-500">Not available yet.</div>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
