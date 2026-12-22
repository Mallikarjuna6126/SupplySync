import React, { useState } from 'react';
import { ArrowRight, Clock, History, ShieldAlert } from 'lucide-react';
import { formatCurrency, formatTimestamp } from '../utils/format';
import { StatusBadge } from './StatusBadge';

export function NegotiationHistory({ history }) {
  const [stageFilter, setStageFilter] = useState('ALL');
  const [activeTab, setActiveTab] = useState('offers');

  const negotiations = (history?.negotiations || []).filter((n) =>
    stageFilter === 'ALL' ? true : n.stage === stageFilter
  );
  const events = history?.events || [];

  return (
    <section className="panel-card p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3">
        <div>
          <h2 className="text-base font-semibold text-white flex items-center gap-2">
            <History className="w-4 h-4 text-cyan-400" />
            Negotiation History &amp; Audit Timeline
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Real alternating offers persisted in SQLite. Public reasons exclude private reservation prices.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-lg bg-navy-950 p-0.5 border border-slate-800 text-xs">
            <button
              type="button"
              onClick={() => setActiveTab('offers')}
              className={`px-3 py-1 rounded-md font-medium ${
                activeTab === 'offers'
                  ? 'bg-cyan-600 text-white'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Offers ({history?.negotiations?.reduce((acc, n) => acc + n.offer_count, 0) || 0})
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('events')}
              className={`px-3 py-1 rounded-md font-medium ${
                activeTab === 'events'
                  ? 'bg-cyan-600 text-white'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Audit Events ({events.length})
            </button>
          </div>

          {activeTab === 'offers' && (
            <select
              value={stageFilter}
              onChange={(e) => setStageFilter(e.target.value)}
              className="bg-navy-800 border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs text-slate-200"
            >
              <option value="ALL">All Stages</option>
              <option value="UPSTREAM">Stage A: Supplier ↔ Mfg</option>
              <option value="DOWNSTREAM">Stage B: Mfg ↔ Retailer</option>
            </select>
          )}
        </div>
      </div>

      {activeTab === 'offers' ? (
        negotiations.length === 0 ? (
          <div className="text-center py-8 text-sm text-slate-400">
            No negotiation offers recorded yet. Start the simulation to watch agents negotiate.
          </div>
        ) : (
          <div className="space-y-4">
            {negotiations.map((neg) => (
              <div
                key={neg.negotiation_id}
                className="rounded-xl bg-navy-950/60 border border-slate-800 overflow-hidden"
              >
                <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 bg-navy-800/80 border-b border-slate-800">
                  <div className="flex flex-wrap items-center gap-2 text-xs font-semibold text-white">
                    <span className="px-2 py-0.5 rounded bg-navy-950 border border-slate-700 font-mono text-cyan-300">
                      {neg.is_renegotiation ? `RENEGOTIATION v${neg.version}` : `INITIAL v${neg.version}`}
                    </span>
                    <span>
                      {neg.stage === 'UPSTREAM' ? 'Stage A' : 'Stage B'}: {neg.seller_role} ↔{' '}
                      {neg.buyer_role}
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <span className="text-slate-400 font-mono">
                      Rounds: {neg.rounds_completed}/{neg.max_rounds}
                    </span>
                    <StatusBadge status={neg.status} />
                  </div>
                </div>

                {neg.failure_reason && (
                  <div className="px-4 py-2 bg-rose-950/25 border-b border-rose-500/20 text-xs text-rose-200 flex items-start gap-2">
                    <ShieldAlert className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
                    <div>
                      <span className="font-semibold">Failure / Fallback: </span>
                      {neg.failure_reason}
                    </div>
                  </div>
                )}

                {neg.offers.length === 0 ? (
                  <div className="px-4 py-3 text-xs text-slate-400">
                    No offers exchanged (zero feasible quantity).
                  </div>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-xs text-left">
                      <thead className="text-[11px] uppercase tracking-wider text-slate-400 bg-navy-950/80">
                        <tr>
                          <th className="px-4 py-2">Round</th>
                          <th className="px-4 py-2">Sender → Receiver</th>
                          <th className="px-4 py-2">Qty</th>
                          <th className="px-4 py-2">Unit Price</th>
                          <th className="px-4 py-2">Delivery</th>
                          <th className="px-4 py-2">Status</th>
                          <th className="px-4 py-2">Public Decision Reason</th>
                          <th className="px-4 py-2">Time</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/70">
                        {neg.offers.map((offer) => (
                          <tr
                            key={offer.offer_id}
                            className={`transition-colors ${
                              offer.status === 'ACCEPTED'
                                ? 'bg-emerald-500/5'
                                : offer.status === 'REJECTED'
                                ? 'bg-rose-500/5'
                                : 'hover:bg-navy-800/40'
                            }`}
                          >
                            <td className="px-4 py-2.5 font-mono text-slate-300">
                              R{offer.round_number}
                            </td>
                            <td className="px-4 py-2.5 whitespace-nowrap">
                              <span className="inline-flex items-center gap-1 font-medium text-slate-200">
                                {offer.sender}
                                <ArrowRight className="w-3 h-3 text-slate-500" />
                                {offer.receiver}
                              </span>
                            </td>
                            <td className="px-4 py-2.5 font-mono text-white whitespace-nowrap">
                              {offer.quantity} u
                            </td>
                            <td className="px-4 py-2.5 font-mono text-cyan-300">
                              {formatCurrency(offer.unit_price)}
                            </td>
                            <td className="px-4 py-2.5 font-mono text-slate-300">
                              {offer.delivery_period}d
                            </td>
                            <td className="px-4 py-2.5 whitespace-nowrap">
                              <StatusBadge status={offer.status} />
                            </td>
                            <td className="px-4 py-2.5 text-slate-300 max-w-md">
                              {offer.reason}
                            </td>
                            <td className="px-4 py-2.5 font-mono text-slate-500 whitespace-nowrap">
                              {formatTimestamp(offer.created_at)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            ))}
          </div>
        )
      ) : events.length === 0 ? (
        <div className="text-center py-8 text-sm text-slate-400">No events logged yet.</div>
      ) : (
        <div className="space-y-2 max-h-[420px] overflow-y-auto pr-1">
          {events.map((ev) => (
            <div
              key={ev.event_id}
              className="flex items-start justify-between gap-3 p-3 rounded-lg bg-navy-950/60 border border-slate-800/80 text-xs"
            >
              <div className="space-y-0.5">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono font-semibold text-cyan-300">
                    {ev.event_type}
                  </span>
                  <span className="text-[11px] px-1.5 py-0.5 rounded bg-navy-800 text-slate-300">
                    {ev.actor}
                  </span>
                </div>
                <p className="text-slate-300">{ev.summary}</p>
              </div>
              <span className="inline-flex items-center gap-1 font-mono text-[11px] text-slate-500 whitespace-nowrap">
                <Clock className="w-3 h-3" />
                {formatTimestamp(ev.created_at)}
              </span>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
