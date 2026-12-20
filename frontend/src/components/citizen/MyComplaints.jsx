import { useEffect, useState } from 'react';
import { Check, Copy, Search } from 'lucide-react';
import { api } from '../../api';

export default function MyComplaints({ initialTicketNo = 'SCC-2026-0123' }) {
  const [query, setQuery] = useState(initialTicketNo);
  const [ticket, setTicket] = useState(null);
  const [recent, setRecent] = useState([]);
  const [error, setError] = useState('');
  const [copied, setCopied] = useState(false);

  const loadTicket = async (tNo) => {
    if (!tNo?.trim()) return;
    setError('');
    try {
      const data = await api.getComplaint(tNo.trim());
      setTicket(data);
    } catch (err) {
      setTicket(null);
      setError(err.message);
    }
  };

  useEffect(() => {
    api.listComplaints(false).then(setRecent).catch(() => {});
  }, []);

  useEffect(() => {
    setQuery(initialTicketNo);
    loadTicket(initialTicketNo);
  }, [initialTicketNo]);

  return (
    <div className="max-w-xl mx-auto space-y-4 pb-8">
      <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-xs space-y-3">
        <h2 className="text-lg font-bold text-slate-900">Intake Receipt &amp; Ticket Lookup</h2>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            loadTicket(query);
          }}
          className="flex gap-2"
        >
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Enter Ticket ID (e.g. SCC-2026-0123)"
              className="w-full font-mono text-sm rounded-xl border border-slate-300 pl-9 pr-3 py-2"
            />
          </div>
          <button type="submit" className="px-4 py-2 rounded-xl bg-teal-700 text-white text-sm font-semibold">
            Lookup
          </button>
        </form>

        {recent.length > 0 && (
          <div className="flex flex-wrap gap-1.5 text-xs">
            <span className="text-slate-400">Recent:</span>
            {recent.slice(0, 5).map((r) => (
              <button
                key={r.ticket_no}
                type="button"
                onClick={() => {
                  setQuery(r.ticket_no);
                  loadTicket(r.ticket_no);
                }}
                className="font-mono px-2 py-0.5 rounded bg-slate-100 hover:bg-teal-50 text-slate-700 hover:text-teal-700"
              >
                {r.ticket_no}
              </button>
            ))}
          </div>
        )}
      </div>

      {error && <div className="rounded-xl bg-red-50 border border-red-200 p-3 text-xs text-red-700">{error}</div>}

      {ticket && (
        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-3 text-sm">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span className="font-mono font-bold text-slate-900 bg-slate-100 px-3 py-1 rounded-lg">
                {ticket.ticket_no}
              </span>
              <button
                type="button"
                onClick={() => {
                  navigator.clipboard?.writeText(ticket.ticket_no);
                  setCopied(true);
                  setTimeout(() => setCopied(false), 1500);
                }}
                className="p-1.5 rounded-lg border border-slate-200"
              >
                {copied ? <Check className="w-4 h-4 text-teal-600" /> : <Copy className="w-4 h-4 text-slate-500" />}
              </button>
            </div>
            <span className="text-xs font-bold uppercase px-2.5 py-1 rounded-full bg-teal-50 text-teal-700">
              {ticket.status}
            </span>
          </div>

          <p className="text-slate-800 font-medium">"{ticket.description_original}"</p>
          {ticket.description_en !== ticket.description_original && (
            <p className="text-xs text-slate-500">Translated (En): {ticket.description_en}</p>
          )}

          <div className="grid grid-cols-2 gap-2 text-xs bg-slate-50 rounded-xl p-3 border border-slate-200">
            <div>
              <span className="text-slate-500">Department:</span>
              <div className="font-semibold text-slate-900">{ticket.department}</div>
            </div>
            <div>
              <span className="text-slate-500">SVM Confidence:</span>
              <div className="font-mono font-semibold text-slate-900">
                {Math.round(ticket.confidence * 100)}% {ticket.needs_review ? '(Manual Review)' : '(Auto-Routed)'}
              </div>
            </div>
            <div>
              <span className="text-slate-500">Language:</span>
              <div className="font-semibold">{ticket.language_detected}</div>
            </div>
            <div>
              <span className="text-slate-500">Location:</span>
              <div className="font-mono">{ticket.ward} ({ticket.latitude}, {ticket.longitude})</div>
            </div>
            {ticket.priority_score !== undefined && (
              <div className="col-span-2 pt-2 border-t border-slate-200 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <span className="text-slate-500">Priority Score: </span>
                  <strong className="font-mono text-slate-900">{ticket.priority_score} / 100</strong>
                  <span className="ml-2 text-[11px] font-semibold text-teal-700">({ticket.risk_band})</span>
                </div>
                <span className="font-mono text-[11px] text-slate-600">
                  S:{ticket.severity_score} · D:{ticket.duplicate_score} · L:{ticket.location_risk} · A:{ticket.age_score}
                </span>
              </div>
            )}
          </div>

          {ticket.attachments?.length > 0 && (
            <div className="flex gap-2">
              {ticket.attachments.map((att) => (
                <img key={att.attachment_id} src={att.file_url} alt="Evidence" className="w-16 h-16 rounded-lg object-cover border" />
              ))}
            </div>
          )}

          <div className="pt-2 border-t border-slate-100 space-y-1.5">
            <div className="text-xs font-bold uppercase text-slate-400">Intake Log</div>
            {ticket.timeline.map((ev, idx) => (
              <div key={idx} className="flex items-center justify-between text-xs">
                <span className="text-slate-700">
                  <strong>{ev.status}</strong> — {ev.remark}
                </span>
                <span className="font-mono text-slate-400">{ev.time}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
