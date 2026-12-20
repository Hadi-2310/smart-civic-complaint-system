import { useEffect, useState } from 'react';
import { BarChart3, CheckCircle2, RefreshCw } from 'lucide-react';
import { api } from '../../api';

export default function ManualReviewQueue({ user, onOpenLogin }) {
  const [complaints, setComplaints] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [metrics, setMetrics] = useState(null);
  const [onlyReview, setOnlyReview] = useState(false);
  const [selections, setSelections] = useState({});
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');

  const loadAll = async () => {
    const [cRes, dRes, mRes] = await Promise.all([
      api.listComplaints(onlyReview),
      api.departments(),
      api.mlMetrics().catch(() => null),
    ]);
    setComplaints(cRes);
    setDepartments(dRes);
    if (mRes && !mRes.error) setMetrics(mRes);
  };

  useEffect(() => {
    loadAll();
  }, [onlyReview]);

  const handleConfirm = async (ticketNo, defaultCode) => {
    setMsg('');
    setErr('');
    if (!user || (user.role !== 'officer' && user.role !== 'admin')) {
      onOpenLogin();
      return;
    }
    const chosenCode = selections[ticketNo] || defaultCode;
    try {
      const updated = await api.confirmReview(ticketNo, chosenCode);
      setComplaints((prev) =>
        onlyReview
          ? prev.filter((item) => item.ticket_no !== ticketNo)
          : prev.map((item) => (item.ticket_no === ticketNo ? updated : item))
      );
      setMsg(`${ticketNo} confirmed and routed to ${chosenCode}.`);
      await loadAll();
    } catch (error) {
      setErr(error.message);
    }
  };

  return (
    <div className="max-w-5xl mx-auto space-y-5 pb-10">
      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-slate-900">
            Module 2 — Linear SVM Classification &amp; Manual Review
          </h2>
          <p className="text-xs text-slate-500">
            Verify incoming auto-routed complaints, confirm low-confidence predictions, and inspect classifier metrics.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setOnlyReview(!onlyReview)}
            className={`px-3 py-1.5 rounded-xl border text-xs font-semibold ${
              onlyReview ? 'bg-amber-50 border-amber-300 text-amber-800' : 'border-slate-300 text-slate-700'
            }`}
          >
            {onlyReview ? 'Showing: Manual Review Only' : 'Filter: Manual Review Only'}
          </button>
          <button
            type="button"
            onClick={loadAll}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-teal-700 text-white text-xs font-semibold"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
        </div>
      </div>

      {metrics && (
        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-4">
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
            <BarChart3 className="w-4 h-4 text-teal-700" /> Linear SVM Evaluation Metrics (80:20 Split + 5-Fold CV)
          </h3>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div className="rounded-xl bg-slate-50 border border-slate-200 p-3">
              <div className="text-slate-500">Held-Out Accuracy</div>
              <div className="font-mono text-xl font-bold text-teal-700 mt-0.5">
                {(metrics.test_accuracy * 100).toFixed(1)}%
              </div>
            </div>
            <div className="rounded-xl bg-slate-50 border border-slate-200 p-3">
              <div className="text-slate-500">Macro F1-Score</div>
              <div className="font-mono text-xl font-bold text-slate-900 mt-0.5">
                {metrics.macro_f1.toFixed(3)}
              </div>
            </div>
            <div className="rounded-xl bg-slate-50 border border-slate-200 p-3">
              <div className="text-slate-500">5-Fold CV Macro F1</div>
              <div className="font-mono text-xl font-bold text-slate-900 mt-0.5">
                {metrics.cv_5fold_macro_f1_mean.toFixed(3)}
              </div>
            </div>
            <div className="rounded-xl bg-slate-50 border border-slate-200 p-3">
              <div className="text-slate-500">Avg Inference Latency</div>
              <div className="font-mono text-xl font-bold text-teal-700 mt-0.5">
                {metrics.avg_inference_ms} ms
              </div>
            </div>
          </div>
          {metrics.malayalam_eval && (
            <div className="text-xs text-slate-600 bg-slate-50 rounded-xl px-3.5 py-2 border border-slate-200">
              <strong>Malayalam Test Set ({metrics.malayalam_eval.samples} pairs):</strong>{' '}
              English ref accuracy {(metrics.malayalam_eval.english_ref_accuracy * 100).toFixed(0)}% vs.
              Translated Malayalam accuracy {(metrics.malayalam_eval.translated_ml_accuracy * 100).toFixed(0)}%
            </div>
          )}
        </div>
      )}

      {msg && (
        <div className="rounded-xl bg-teal-50 border border-teal-200 p-3 text-xs text-teal-800 flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4" /> {msg}
        </div>
      )}
      {err && <div className="rounded-xl bg-red-50 border border-red-200 p-3 text-xs text-red-700">{err}</div>}

      <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 border-b border-slate-200 text-[11px] font-bold uppercase text-slate-500">
            <tr>
              <th className="py-2.5 px-4">Ticket</th>
              <th className="py-2.5 px-4">Complaint Text</th>
              <th className="py-2.5 px-4">Prediction &amp; Confidence</th>
              <th className="py-2.5 px-4">Status</th>
              <th className="py-2.5 px-4 text-right">Manual Review</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {complaints.map((c) => (
              <tr key={c.ticket_no} className={c.needs_review ? 'bg-amber-50/50' : ''}>
                <td className="py-3 px-4 font-mono font-bold">{c.ticket_no}</td>
                <td className="py-3 px-4 max-w-xs">
                  <div className="text-slate-800">{c.description_en}</div>
                  <div className="text-[11px] text-slate-400">
                    {c.language_detected} • {c.ward}
                  </div>
                </td>
                <td className="py-3 px-4">
                  <div className="font-semibold">{c.department}</div>
                  <div className="font-mono text-[11px] text-slate-500">
                    {Math.round(c.confidence * 100)}% confidence
                  </div>
                </td>
                <td className="py-3 px-4">
                  <span
                    className={`px-2 py-0.5 rounded-full font-semibold ${
                      c.needs_review ? 'bg-amber-100 text-amber-800' : 'bg-teal-50 text-teal-700'
                    }`}
                  >
                    {c.needs_review ? 'Needs Review' : c.status}
                  </span>
                </td>
                <td className="py-3 px-4 text-right">
                  {c.needs_review ? (
                    <div className="inline-flex items-center gap-1.5">
                      <select
                        value={selections[c.ticket_no] || c.department_code}
                        onChange={(e) =>
                          setSelections((prev) => ({ ...prev, [c.ticket_no]: e.target.value }))
                        }
                        className="rounded-lg border border-slate-300 px-2 py-1 bg-white"
                      >
                        {departments.map((d) => (
                          <option key={d.code} value={d.code}>
                            {d.code}
                          </option>
                        ))}
                      </select>
                      <button
                        type="button"
                        onClick={() => handleConfirm(c.ticket_no, c.department_code)}
                        className="px-2.5 py-1 rounded-lg bg-teal-700 hover:bg-teal-800 text-white font-semibold"
                      >
                        Confirm
                      </button>
                    </div>
                  ) : (
                    <span className="text-[11px] font-medium text-slate-400">Confirmed</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
