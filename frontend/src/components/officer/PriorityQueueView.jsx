import { useEffect, useState } from 'react';
import { Flame, ListOrdered, RefreshCw, Search } from 'lucide-react';
import { api } from '../../api';

const RISK_STYLE = {
  'High risk': 'bg-red-50 text-red-700 border-red-200',
  Routine: 'bg-amber-50 text-amber-800 border-amber-200',
  Normal: 'bg-slate-100 text-slate-700 border-slate-200',
};

export default function PriorityQueueView() {
  const [queueData, setQueueData] = useState({ items: [], summary: {}, weights: {}, wards: [] });
  const [departments, setDepartments] = useState([]);
  const [search, setSearch] = useState('');
  const [ward, setWard] = useState('All');
  const [department, setDepartment] = useState('All');
  const [severity, setSeverity] = useState('All');
  const [loading, setLoading] = useState(true);

  const loadQueue = async () => {
    setLoading(true);
    try {
      const [qRes, dRes] = await Promise.all([
        api.getQueue({ search, ward, department, severity }),
        api.departments(),
      ]);
      setQueueData(qRes);
      setDepartments(dRes);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadQueue();
  }, [search, ward, department, severity]);

  const summary = queueData.summary || {};
  const w = queueData.weights || {};

  return (
    <div className="max-w-5xl mx-auto space-y-4 pb-10">
      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-slate-900 flex items-center gap-2">
            <ListOrdered className="w-5 h-5 text-teal-700" /> Phase 2.2 — Ranked Min-Heap Priority Queue
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            P = 100 × ({w.w_severity ?? 0.40}·S + {w.w_duplicate ?? 0.25}·D + {w.w_location ?? 0.20}·L +{' '}
            {w.w_age ?? 0.15}·A) — served from Python <code className="font-mono">heapq</code> Min-Heap
          </p>
        </div>
        <button
          type="button"
          onClick={loadQueue}
          className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-teal-700 hover:bg-teal-800 text-white text-xs font-semibold cursor-pointer"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} /> Refresh Queue
        </button>
      </div>

      {/* Summary Metrics */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-xs">
          <div className="text-[11px] font-bold uppercase text-slate-500">Min-Heap Size</div>
          <div className="text-2xl font-bold text-slate-900 mt-1">{summary.open_count ?? 0} Open Tickets</div>
          <div className="text-xs text-teal-700 mt-1">O(1) top-root peek • O(log n) updates</div>
        </div>
        <div className="bg-red-50/70 rounded-2xl border border-red-200 p-4 shadow-xs">
          <div className="text-[11px] font-bold uppercase text-red-700">High Risk (≥ 70)</div>
          <div className="text-2xl font-bold text-red-700 mt-1 flex items-center gap-1.5">
            <Flame className="w-5 h-5" /> {summary.high_risk_count ?? 0}
          </div>
          <div className="text-xs text-red-700 mt-1">Surfaced ahead of older routine tickets</div>
        </div>
        <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-xs">
          <div className="text-[11px] font-bold uppercase text-slate-500">Top Ranked Ticket</div>
          <div className="font-mono text-xl font-bold text-teal-700 mt-1">
            {summary.top_ticket_no || '—'} ({summary.top_priority_score ?? 0})
          </div>
          <div className="text-xs text-slate-500 mt-1">Manual review pending: {summary.needs_review_count ?? 0}</div>
        </div>
      </div>

      {/* Filters */}
      <div className="bg-white rounded-2xl border border-slate-200 p-3.5 shadow-xs flex flex-wrap gap-2.5 text-xs">
        <div className="relative flex-1 min-w-[180px]">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search ticket, issue, ward..."
            className="w-full rounded-xl border border-slate-300 pl-9 pr-3 py-2"
          />
        </div>
        <select value={ward} onChange={(e) => setWard(e.target.value)} className="rounded-xl border border-slate-300 px-3 py-2 bg-white">
          <option value="All">All Wards</option>
          {(queueData.wards || []).map((wName) => (
            <option key={wName} value={wName}>
              {wName}
            </option>
          ))}
        </select>
        <select
          value={department}
          onChange={(e) => setDepartment(e.target.value)}
          className="rounded-xl border border-slate-300 px-3 py-2 bg-white"
        >
          <option value="All">All Departments</option>
          {departments.map((d) => (
            <option key={d.code} value={d.code}>
              {d.name}
            </option>
          ))}
        </select>
        <select
          value={severity}
          onChange={(e) => setSeverity(e.target.value)}
          className="rounded-xl border border-slate-300 px-3 py-2 bg-white"
        >
          <option value="All">All Risk Bands</option>
          <option value="High">High</option>
          <option value="Medium">Medium</option>
          <option value="Low">Low</option>
        </select>
      </div>

      {/* Ranked Table */}
      <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 border-b border-slate-200 text-[11px] font-bold uppercase text-slate-500">
              <tr>
                <th className="py-2.5 px-4">Rank</th>
                <th className="py-2.5 px-3">Ticket &amp; Issue</th>
                <th className="py-2.5 px-3">Department</th>
                <th className="py-2.5 px-3">Priority Score</th>
                <th className="py-2.5 px-4">Factors (S / D / L / A)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {queueData.items.map((item, idx) => (
                <tr key={item.ticket_no} className="hover:bg-slate-50">
                  <td className="py-3 px-4 font-mono font-bold text-slate-500">#{idx + 1}</td>
                  <td className="py-3 px-3 max-w-xs">
                    <div className="flex items-center gap-1.5">
                      <span className="font-mono font-bold text-slate-900">{item.ticket_no}</span>
                      {item.needs_review && (
                        <span className="px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 text-[10px] font-semibold">
                          Review
                        </span>
                      )}
                    </div>
                    <div className="text-slate-600 line-clamp-1 mt-0.5">{item.description_en}</div>
                    <div className="text-[11px] text-teal-700 mt-0.5">{item.location_reason}</div>
                  </td>
                  <td className="py-3 px-3">
                    <div className="font-semibold text-slate-800">{item.department}</div>
                    <div className="text-[11px] text-slate-500">{item.ward}</div>
                  </td>
                  <td className="py-3 px-3">
                    <div className="flex items-center gap-2">
                      <span className="font-mono font-bold text-slate-900 w-10">{item.priority_score}</span>
                      <span className={`px-2 py-0.5 rounded-full border text-[10px] font-semibold ${RISK_STYLE[item.risk_band] || RISK_STYLE.Normal}`}>
                        {item.risk_band}
                      </span>
                    </div>
                    <div className="w-28 h-1.5 bg-slate-200 rounded-full mt-1.5 overflow-hidden">
                      <div
                        className={`h-full rounded-full ${
                          item.priority_score >= 70
                            ? 'bg-red-600'
                            : item.priority_score >= 50
                            ? 'bg-amber-500'
                            : 'bg-teal-600'
                        }`}
                        style={{ width: `${Math.min(100, item.priority_score)}%` }}
                      />
                    </div>
                  </td>
                  <td className="py-3 px-4 font-mono text-[11px] text-slate-600 whitespace-nowrap">
                    S:{item.severity_score} · D:{item.duplicate_score} ({item.duplicate_count}) · L:{item.location_risk} · A:{item.age_score}
                  </td>
                </tr>
              ))}
              {queueData.items.length === 0 && (
                <tr>
                  <td colSpan={5} className="py-8 text-center text-slate-500">
                    No open tickets match the current filter.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
