import { useState } from 'react';
import { LogIn, LogOut, ShieldCheck, User } from 'lucide-react';
import { api, setAuthSession } from '../../api';

export default function CitizenProfile({ user, onAuthChange }) {
  const [email, setEmail] = useState('citizen@civic.local');
  const [password, setPassword] = useState('citizen123');
  const [otpMode, setOtpMode] = useState(false);
  const [otpCode, setOtpCode] = useState('');
  const [demoOtpHint, setDemoOtpHint] = useState('');
  const [statusMsg, setStatusMsg] = useState('');
  const [error, setError] = useState('');

  const handleLogin = async (e) => {
    e.preventDefault();
    setError('');
    try {
      const res = await api.login(email, password);
      setAuthSession(res.token, res.user);
      onAuthChange(res.user);
      setStatusMsg('Signed in successfully.');
    } catch (err) {
      setError(err.message);
    }
  };

  const handleSendOtp = async () => {
    setError('');
    try {
      const res = await api.sendOtp(email);
      setDemoOtpHint(res.demo_otp);
      setStatusMsg(`OTP sent to ${email} (dev demo code: ${res.demo_otp})`);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleVerifyOtp = async (e) => {
    e.preventDefault();
    setError('');
    try {
      const res = await api.verifyOtp({ email, otp: otpCode });
      setAuthSession(res.token, res.user);
      onAuthChange(res.user);
      setStatusMsg('OTP verified and signed in.');
    } catch (err) {
      setError(err.message);
    }
  };

  const handleLangChange = async (lang) => {
    try {
      const res = await api.updateProfile({ preferred_language: lang });
      setAuthSession(localStorage.getItem('civic_token'), res.user);
      onAuthChange(res.user);
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className="max-w-xl mx-auto space-y-4 pb-8">
      {user ? (
        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className="w-11 h-11 rounded-full bg-teal-100 text-teal-800 flex items-center justify-center">
                <User className="w-5 h-5" />
              </div>
              <div>
                <h2 className="text-base font-bold text-slate-900">{user.full_name}</h2>
                <p className="text-xs text-slate-500">
                  {user.email_masked} • {user.phone_masked}
                </p>
              </div>
            </div>
            <span className="inline-flex items-center gap-1 text-xs font-semibold px-2.5 py-1 rounded-full bg-teal-50 text-teal-700 capitalize">
              <ShieldCheck className="w-3.5 h-3.5" /> {user.role}
            </span>
          </div>

          <div className="pt-2 border-t border-slate-100 flex items-center justify-between">
            <div>
              <div className="text-sm font-semibold text-slate-800">Preferred Intake Language</div>
              <div className="text-xs text-slate-500">Default language for speech recognition</div>
            </div>
            <select
              value={user.preferred_language}
              onChange={(e) => handleLangChange(e.target.value)}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
            >
              <option value="English">English</option>
              <option value="Malayalam">Malayalam</option>
            </select>
          </div>

          <button
            type="button"
            onClick={() => {
              setAuthSession('', null);
              onAuthChange(null);
            }}
            className="w-full py-2.5 rounded-xl border border-slate-300 hover:bg-slate-50 text-sm font-semibold text-slate-700 flex items-center justify-center gap-2"
          >
            <LogOut className="w-4 h-4" /> Sign Out
          </button>
        </div>
      ) : (
        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-slate-900">Citizen Verification &amp; Sign In</h2>
            <button
              type="button"
              onClick={() => setOtpMode(!otpMode)}
              className="text-xs font-semibold text-teal-700 hover:underline"
            >
              {otpMode ? 'Use Password' : 'Use Email OTP'}
            </button>
          </div>

          {!otpMode ? (
            <form onSubmit={handleLogin} className="space-y-3">
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
              />
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
              />
              <button
                type="submit"
                className="w-full py-2.5 rounded-xl bg-teal-700 hover:bg-teal-800 text-white text-sm font-semibold flex items-center justify-center gap-2"
              >
                <LogIn className="w-4 h-4" /> Sign In
              </button>
            </form>
          ) : (
            <form onSubmit={handleVerifyOtp} className="space-y-3">
              <div className="flex gap-2">
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="flex-1 rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
                <button
                  type="button"
                  onClick={handleSendOtp}
                  className="px-3.5 py-2.5 rounded-xl border border-teal-700 text-teal-700 text-xs font-semibold"
                >
                  Send OTP
                </button>
              </div>
              <input
                type="text"
                value={otpCode}
                onChange={(e) => setOtpCode(e.target.value)}
                placeholder={demoOtpHint ? `Enter OTP (${demoOtpHint})` : 'Enter 6-digit OTP'}
                className="w-full font-mono rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
              />
              <button type="submit" className="w-full py-2.5 rounded-xl bg-teal-700 text-white text-sm font-semibold">
                Verify OTP
              </button>
            </form>
          )}
        </div>
      )}
      {statusMsg && <p className="text-xs text-teal-700 font-medium text-center">{statusMsg}</p>}
      {error && <p className="text-xs text-red-600 font-medium text-center">{error}</p>}
    </div>
  );
}
