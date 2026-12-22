import React from 'react';
import {
  AlertCircle,
  Loader2,
  RefreshCw,
  ShieldCheck,
  Workflow,
  X,
} from 'lucide-react';
import { useSimulation } from './hooks/useSimulation';
import { JudgeControls } from './components/JudgeControls';
import { OverviewCards } from './components/OverviewCards';
import { SupplyChainFlow } from './components/SupplyChainFlow';
import { AgentsPanel } from './components/AgentsPanel';
import { MetricsCharts } from './components/MetricsCharts';
import { NegotiationHistory } from './components/NegotiationHistory';
import { StatusBadge } from './components/StatusBadge';

export default function App() {
  const {
    scenarios,
    recentSimulations,
    simState,
    history,
    comparison,
    backendStatus,
    loading,
    actionLabel,
    error,
    setError,
    refreshAll,
    createSimulation,
    selectSimulation,
    startNegotiation,
    triggerShock,
    triggerReplan,
    fetchComparison,
    resetSimulation,
  } = useSimulation();

  return (
    <div className="min-h-screen bg-navy-950 text-slate-100">
      {/* Top Navbar */}
      <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-navy-950/90 backdrop-blur">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-3.5 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-cyan-500 to-blue-700 flex items-center justify-center shadow-lg">
              <Workflow className="w-5 h-5 text-white" />
            </div>
            <div>
              <h1 className="text-lg font-bold tracking-tight text-white leading-none">
                SUPPLYSYNC <span className="text-cyan-400">AI</span>
              </h1>
              <p className="text-[11px] text-slate-400 mt-0.5">
                IGNITE 2026 · PS5 Multi-Agent Negotiation &amp; Dynamic Replanning Engine
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {loading && (
              <span className="inline-flex items-center gap-1.5 text-xs text-cyan-300 bg-cyan-500/10 border border-cyan-500/30 rounded-full px-3 py-1">
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
                {actionLabel || 'Working...'}
              </span>
            )}
            <span className="inline-flex items-center gap-1.5 text-xs text-slate-300 bg-navy-900 border border-slate-800 rounded-full px-3 py-1">
              <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />
              API: <StatusBadge status={backendStatus} className="border-0 bg-transparent px-0 py-0" />
            </span>
            {simState && <StatusBadge status={simState.status} />}
            {simState && (
              <button
                type="button"
                className="btn-secondary text-xs py-1.5 px-2.5"
                onClick={refreshAll}
                disabled={loading}
                title="Refresh simulation state from backend"
              >
                <RefreshCw className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6 space-y-6">
        {/* Error Banner */}
        {error && (
          <div className="rounded-xl bg-rose-950/40 border border-rose-500/40 px-4 py-3 flex items-center justify-between gap-3 text-sm text-rose-200">
            <div className="flex items-center gap-2">
              <AlertCircle className="w-4 h-4 text-rose-400 shrink-0" />
              <span>{error}</span>
            </div>
            <button
              type="button"
              onClick={() => setError('')}
              className="text-rose-300 hover:text-white"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        )}

        {/* Judge Controls */}
        <JudgeControls
          scenarios={scenarios}
          recentSimulations={recentSimulations}
          simState={simState}
          loading={loading}
          onCreate={createSimulation}
          onSelectSimulation={selectSimulation}
          onStart={startNegotiation}
          onShock={triggerShock}
          onReplan={triggerReplan}
          onCompare={fetchComparison}
          onReset={resetSimulation}
        />

        {/* KPI Overview */}
        <OverviewCards simState={simState} />

        {/* Live Supply Chain Diagram */}
        <SupplyChainFlow simState={simState} />

        {/* Metrics & Centralized Comparison Charts */}
        <MetricsCharts simState={simState} comparison={comparison} />

        {/* Autonomous Agents Overview */}
        <AgentsPanel simState={simState} />

        {/* Chronological Negotiation History & Audit Events */}
        <NegotiationHistory history={history} />

        {/* Footer */}
        <footer className="text-center text-[11px] text-slate-500 pt-2 pb-6 space-y-1">
          <p>
            All agent offers, utilities, counteroffers, fallback allocations, and SciPy LP baseline results are computed in real time by the Python backend.
          </p>
          <p>
            Simulated information privacy: private reservation prices, production costs, and internal thresholds are never exposed in public API responses.
          </p>
        </footer>
      </main>
    </div>
  );
}
