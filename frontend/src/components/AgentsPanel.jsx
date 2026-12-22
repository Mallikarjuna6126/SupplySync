import React from 'react';
import { Lock, Factory, ShoppingBag, Truck } from 'lucide-react';
import { StatusBadge } from './StatusBadge';

const ROLE_META = {
  SUPPLIER: { title: 'Supplier Agent', icon: Truck, color: 'text-emerald-400' },
  MANUFACTURER: { title: 'Manufacturer Agent', icon: Factory, color: 'text-cyan-400' },
  RETAILER: { title: 'Retailer Agent', icon: ShoppingBag, color: 'text-violet-400' },
};

export function AgentsPanel({ simState }) {
  const agents = simState?.agents || [];

  return (
    <section className="panel-card p-5">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
        <div>
          <h2 className="text-base font-semibold text-white">Autonomous Agents</h2>
          <p className="text-xs text-slate-400">
            Independent utility policies &amp; public activity counters. Private reservation prices and thresholds are strictly hidden.
          </p>
        </div>
        <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-500/10 border border-emerald-500/30 text-[11px] font-medium text-emerald-300">
          <Lock className="w-3 h-3" />
          Private State Protected
        </span>
      </div>

      {agents.length === 0 ? (
        <div className="text-sm text-slate-400 py-6 text-center">
          Create a simulation to initialize the three autonomous agents.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {agents.map((ag) => {
            const meta = ROLE_META[ag.role] || {
              title: ag.role,
              icon: Factory,
              color: 'text-cyan-400',
            };
            const Icon = meta.icon;
            return (
              <div
                key={ag.agent_id}
                className="rounded-xl bg-navy-800/70 border border-slate-800 p-4 flex flex-col justify-between"
              >
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 font-semibold text-white text-sm">
                      <Icon className={`w-4 h-4 ${meta.color}`} />
                      {meta.title}
                    </div>
                    <StatusBadge status={ag.status} />
                  </div>

                  <ul className="mt-3 space-y-1 text-xs text-slate-400 list-disc list-inside">
                    {(ag.public_objectives || []).map((obj, idx) => (
                      <li key={idx}>{obj}</li>
                    ))}
                  </ul>
                </div>

                <div className="mt-4 pt-3 border-t border-slate-700/70 grid grid-cols-4 gap-2 text-center font-mono">
                  <div>
                    <div className="text-sm font-bold text-white">{ag.proposals_sent}</div>
                    <div className="text-[10px] text-slate-400">Sent</div>
                  </div>
                  <div>
                    <div className="text-sm font-bold text-cyan-300">
                      {ag.counteroffers_sent}
                    </div>
                    <div className="text-[10px] text-slate-400">Counter</div>
                  </div>
                  <div>
                    <div className="text-sm font-bold text-emerald-300">
                      {ag.offers_accepted}
                    </div>
                    <div className="text-[10px] text-slate-400">Accepted</div>
                  </div>
                  <div>
                    <div className="text-sm font-bold text-rose-300">
                      {ag.offers_rejected}
                    </div>
                    <div className="text-[10px] text-slate-400">Rejected</div>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
