import { useState } from 'react';
import { ClipboardList, Landmark, ListOrdered, LogIn, Megaphone, ShieldCheck, User, X } from 'lucide-react';
import { api, getStoredUser, setAuthSession } from './api';
import SubmitComplaint from './components/citizen/SubmitComplaint';
import MyComplaints from './components/citizen/MyComplaints';
import CitizenProfile from './components/citizen/CitizenProfile';
import ManualReviewQueue from './components/officer/ManualReviewQueue';
import PriorityQueueView from './components/officer/PriorityQueueView';

export default function App() {
  const [tab, setTab] = useState('report'); // 'report' | 'receipts' | 'review' | 'profile'
  const [selectedTicket, setSelectedTicket] = useState('SCC-2026-0123');
  const [user, setUser] = useState(() => getStoredUser());
  const [loginOpen, setLoginOpen] = useState(false);
  const [email, setEmail] = useState('officer.roads@civic.local');
  const [password, setPassword] = useState('officer123');
  const [loginErr, setLoginErr] = useState('');

  const quickLogin = async (demoEmail, demoPassword) => {
    setLoginErr('');
    try {
      const res = await api.login(demoEmail, demoPassword);
      setAuthSession(res.token, res.user);
      setUser(res.user);
      setLoginOpen(false);
    } catch (err) {
      setLoginErr(err.message);
    }
  };

  return (
    <div className="min-h-screen flex flex-col bg-slate-100 text-slate-900">
      <header className="sticky top-0 z-30 bg-white border-b border-slate-200 px-4 py-3">
        <div className="max-w-5xl mx-auto flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-teal-700 text-white flex items-center justify-center">
              <Landmark className="w-5 h-5" />
            </div>
            <div>
              <h1 className="text-sm sm:text-base font-bold text-slate-900 leading-tight">
                Smart Civic Sense
              </h1>
              <p className="text-[11px] text-slate-500">
                Phase 2.2 — Classification, Priority Scoring &amp; Min-Heap Queue
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <div className="inline-flex rounded-xl bg-slate-100 p-1 border border-slate-200 text-xs">
              {[
                { id: 'report', label: 'Report Issue', icon: Megaphone },
                { id: 'queue', label: 'Priority Queue', icon: ListOrdered },
                { id: 'receipts', label: 'Ticket Lookup', icon: ClipboardList },
                { id: 'review', label: 'ML & Review', icon: ShieldCheck },
                { id: 'profile', label: 'Profile', icon: User },
              ].map((item) => {
                const Icon = item.icon;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setTab(item.id)}
                    className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg font-semibold transition cursor-pointer ${
                      tab === item.id ? 'bg-teal-700 text-white' : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    <Icon className="w-3.5 h-3.5" />
                    <span className="hidden sm:inline">{item.label}</span>
                  </button>
                );
              })}
            </div>

            <button
              type="button"
              onClick={() => setLoginOpen(true)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700"
            >
              <LogIn className="w-3.5 h-3.5 text-teal-700" />
              {user ? `${user.full_name.split(' ')[0]} (${user.role})` : 'Sign In'}
            </button>
          </div>
        </div>
      </header>

      <main className="flex-1 px-4 pt-5">
        {tab === 'report' && (
          <SubmitComplaint
            user={user}
            onSubmitted={(tNo) => {
              setSelectedTicket(tNo);
              setTab('receipts');
            }}
          />
        )}
        {tab === 'queue' && <PriorityQueueView />}
        {tab === 'receipts' && <MyComplaints initialTicketNo={selectedTicket} />}
        {tab === 'review' && (
          <ManualReviewQueue user={user} onOpenLogin={() => setLoginOpen(true)} />
        )}
        {tab === 'profile' && <CitizenProfile user={user} onAuthChange={setUser} />}
      </main>

      {loginOpen && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-md w-full p-5 space-y-4 shadow-xl">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-slate-900">Sign In / Switch Demo Role</h3>
              <button type="button" onClick={() => setLoginOpen(false)} className="p-1 text-slate-400">
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="grid grid-cols-3 gap-2 text-xs">
              <button
                type="button"
                onClick={() => quickLogin('citizen@civic.local', 'citizen123')}
                className="py-2 rounded-xl border border-slate-300 hover:bg-teal-50 font-semibold"
              >
                Citizen
              </button>
              <button
                type="button"
                onClick={() => quickLogin('officer.roads@civic.local', 'officer123')}
                className="py-2 rounded-xl border border-slate-300 hover:bg-teal-50 font-semibold"
              >
                Officer
              </button>
              <button
                type="button"
                onClick={() => quickLogin('admin@civic.local', 'admin123')}
                className="py-2 rounded-xl border border-slate-300 hover:bg-teal-50 font-semibold"
              >
                Admin
              </button>
            </div>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                quickLogin(email, password);
              }}
              className="space-y-3 pt-2 border-t border-slate-100"
            >
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
              {loginErr && <p className="text-xs text-red-600">{loginErr}</p>}
              <button type="submit" className="w-full py-2.5 rounded-xl bg-teal-700 text-white text-sm font-semibold">
                Sign In
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
