import React, { useEffect, useState } from 'react';
import {
  Play,
  Plus,
  RefreshCw,
  RotateCcw,
  SlidersHorizontal,
  Zap,
  GitBranch,
  Scale,
} from 'lucide-react';

export function JudgeControls({
  scenarios,
  recentSimulations,
  simState,
  loading,
  onCreate,
  onSelectSimulation,
  onStart,
  onShock,
  onReplan,
  onCompare,
  onReset,
}) {
  const [selectedKey, setSelectedKey] = useState('sudden_shortage');
  const [showCustom, setShowCustom] = useState(false);
  const [customInputs, setCustomInputs] = useState({
    supplier_stock: '',
    manufacturer_requirement: '',
    manufacturer_capacity: '',
    essential_demand: '',
    standard_demand: '',
    discretionary_demand: '',
    max_rounds: '8',
  });
  const [shockStock, setShockStock] = useState('50');
  const [shockReason, setShockReason] = useState('Sudden supplier raw-material outage');

  useEffect(() => {
    const preset = scenarios.find((s) => s.scenario_key === selectedKey);
    if (preset?.recommended_shock_stock !== undefined) {
      setShockStock(String(preset.recommended_shock_stock));
    }
  }, [selectedKey, scenarios]);

  useEffect(() => {
    if (simState?.overview) {
      const curr = simState.overview.current_supplier_stock;
      const suggested = Math.max(0, Math.floor(curr / 2));
      if (Number(shockStock) >= curr && curr > 0) {
        setShockStock(String(suggested));
      }
    }
  }, [simState?.simulation_id, simState?.overview?.current_supplier_stock]);

  const handleCreate = () => {
    const overrides = {};
    Object.entries(customInputs).forEach(([k, v]) => {
      if (v !== '' && v !== null && !Number.isNaN(Number(v))) {
        overrides[k] = Number(v);
      }
    });
    onCreate({
      scenario_key: selectedKey,
      overrides: Object.keys(overrides).length > 0 ? overrides : undefined,
    });
  };

  const status = simState?.status;
  const canStart = Boolean(simState && status === 'CREATED');
  const canShock = Boolean(
    simState &&
      simState.current_version >= 1 &&
      simState.overview?.current_supplier_stock > 0
  );
  const canReplan = Boolean(simState && simState.shock_applied && simState.current_version >= 1);
  const canCompare = Boolean(simState && simState.current_version >= 1);

  return (
    <section className="panel-card p-5 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3.5">
        <div>
          <h2 className="text-base font-semibold text-white flex items-center gap-2">
            <SlidersHorizontal className="w-4 h-4 text-cyan-400" />
            Judge Simulation Controls
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Every action calls the live FastAPI engine and updates persistent SQLite state.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {recentSimulations.length > 0 && (
            <select
              className="bg-navy-800 border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs text-slate-200 max-w-[230px]"
              value={simState?.simulation_id || ''}
              onChange={(e) => e.target.value && onSelectSimulation(e.target.value)}
              disabled={loading}
            >
              <option value="" disabled>
                Load saved run...
              </option>
              {recentSimulations.map((s) => (
                <option key={s.simulation_id} value={s.simulation_id}>
                  {s.name} ({s.status})
                </option>
              ))}
            </select>
          )}
          <button
            type="button"
            className="btn-secondary text-xs py-1.5 px-2.5"
            onClick={() => setShowCustom((v) => !v)}
          >
            {showCustom ? 'Hide Overrides' : 'Custom Inputs'}
          </button>
        </div>
      </div>

      {/* Scenario presets */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        {scenarios.map((sc) => {
          const active = selectedKey === sc.scenario_key;
          return (
            <button
              key={sc.scenario_key}
              type="button"
              onClick={() => setSelectedKey(sc.scenario_key)}
              className={`text-left p-3.5 rounded-xl border transition-all ${
                active
                  ? 'bg-cyan-500/10 border-cyan-500/60 shadow-inner'
                  : 'bg-navy-800/70 border-slate-800 hover:border-slate-600'
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <div className="text-sm font-semibold text-white">{sc.name}</div>
                {active && (
                  <span className="w-2 h-2 rounded-full bg-cyan-400 mt-1.5 shrink-0" />
                )}
              </div>
              <p className="text-xs text-slate-400 mt-1.5 leading-relaxed line-clamp-2">
                {sc.description}
              </p>
              <div className="flex flex-wrap gap-2 mt-2.5 text-[11px] font-mono text-slate-300">
                <span className="px-2 py-0.5 rounded bg-navy-950/70 border border-slate-800">
                  Stock: {sc.initial_supplier_stock}
                </span>
                <span className="px-2 py-0.5 rounded bg-navy-950/70 border border-slate-800">
                  Cap: {sc.manufacturer_capacity}
                </span>
                <span className="px-2 py-0.5 rounded bg-navy-950/70 border border-slate-800">
                  Demand: {sc.total_retailer_demand}
                </span>
              </div>
            </button>
          );
        })}
      </div>

      {/* Optional custom input overrides */}
      {showCustom && (
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3 p-3.5 rounded-lg bg-navy-950/70 border border-slate-800">
          {[
            ['supplier_stock', 'Supplier Stock'],
            ['manufacturer_requirement', 'Mfg Req Qty'],
            ['manufacturer_capacity', 'Mfg Capacity'],
            ['essential_demand', 'Essential Dem'],
            ['standard_demand', 'Standard Dem'],
            ['discretionary_demand', 'Discret. Dem'],
            ['max_rounds', 'Max Rounds'],
          ].map(([field, label]) => (
            <label key={field} className="block">
              <span className="text-[11px] text-slate-400 block mb-1">{label}</span>
              <input
                type="number"
                min="0"
                placeholder="preset"
                value={customInputs[field]}
                onChange={(e) =>
                  setCustomInputs((prev) => ({ ...prev, [field]: e.target.value }))
                }
                className="w-full bg-navy-900 border border-slate-700 rounded-md px-2.5 py-1.5 text-xs text-white focus:outline-none focus:border-cyan-500"
              />
            </label>
          ))}
        </div>
      )}

      {/* Primary workflow buttons */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-end">
        <div className="lg:col-span-7 flex flex-wrap gap-2.5">
          <button
            type="button"
            className="btn-primary"
            disabled={loading}
            onClick={handleCreate}
          >
            <Plus className="w-4 h-4" />
            Create Simulation
          </button>

          <button
            type="button"
            className="btn-primary bg-emerald-600 hover:bg-emerald-500"
            disabled={loading || !canStart}
            onClick={onStart}
          >
            <Play className="w-4 h-4" />
            Start Negotiation
          </button>

          <button
            type="button"
            className="btn-amber"
            disabled={loading || !canReplan}
            onClick={onReplan}
          >
            <GitBranch className="w-4 h-4" />
            Trigger Replanning
          </button>

          <button
            type="button"
            className="btn-secondary"
            disabled={loading || !canCompare}
            onClick={onCompare}
          >
            <Scale className="w-4 h-4" />
            Compare Planner
          </button>

          <button
            type="button"
            className="btn-secondary"
            disabled={loading || !simState}
            onClick={onReset}
          >
            <RotateCcw className="w-4 h-4" />
            Reset
          </button>
        </div>

        {/* Dynamic stock shock panel */}
        <div className="lg:col-span-5 flex flex-wrap sm:flex-nowrap items-end gap-2.5 p-3 rounded-xl bg-rose-950/20 border border-rose-500/30">
          <label className="w-24 shrink-0">
            <span className="text-[11px] text-rose-200 font-medium block mb-1">
              New Stock
            </span>
            <input
              type="number"
              min="0"
              max={simState?.overview?.current_supplier_stock ?? 1000}
              value={shockStock}
              onChange={(e) => setShockStock(e.target.value)}
              disabled={!canShock || loading}
              className="w-full bg-navy-950 border border-rose-500/40 rounded-lg px-2.5 py-1.5 text-sm font-mono text-white focus:outline-none focus:border-rose-400 disabled:opacity-50"
            />
          </label>
          <label className="flex-1 min-w-[140px]">
            <span className="text-[11px] text-rose-200 font-medium block mb-1">
              Disruption Reason
            </span>
            <input
              type="text"
              value={shockReason}
              onChange={(e) => setShockReason(e.target.value)}
              disabled={!canShock || loading}
              className="w-full bg-navy-950 border border-rose-500/40 rounded-lg px-2.5 py-1.5 text-xs text-white focus:outline-none focus:border-rose-400 disabled:opacity-50"
            />
          </label>
          <button
            type="button"
            className="btn-danger shrink-0 py-1.5"
            disabled={loading || !canShock}
            onClick={() => onShock(Number(shockStock), shockReason)}
          >
            <Zap className="w-4 h-4" />
            Apply Shock
          </button>
        </div>
      </div>
    </section>
  );
}
