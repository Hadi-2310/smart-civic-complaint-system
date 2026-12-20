const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api';

export function getToken() {
  return localStorage.getItem('civic_token') || '';
}

export function setAuthSession(token, user) {
  if (token) {
    localStorage.setItem('civic_token', token);
  } else {
    localStorage.removeItem('civic_token');
  }
  if (user) {
    localStorage.setItem('civic_user', JSON.stringify(user));
  } else {
    localStorage.removeItem('civic_user');
  }
}

export function getStoredUser() {
  try {
    const raw = localStorage.getItem('civic_user');
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

async function apiFetch(path, options = {}) {
  const token = getToken();
  const headers = { ...(options.headers || {}) };
  if (!(options.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  const contentType = res.headers.get('content-type') || '';
  const data = contentType.includes('application/json') ? await res.json() : await res.text();
  if (!res.ok) {
    const msg = (data && data.error) || `Request failed (${res.status})`;
    throw new Error(msg);
  }
  return data;
}

export const api = {
  health: () => apiFetch('/health'),
  departments: () => apiFetch('/departments'),
  mlMetrics: () => apiFetch('/ml-metrics'),
  login: (email, password) =>
    apiFetch('/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) }),
  sendOtp: (email) =>
    apiFetch('/auth/send-otp', { method: 'POST', body: JSON.stringify({ email }) }),
  verifyOtp: (payload) =>
    apiFetch('/auth/verify-otp', { method: 'POST', body: JSON.stringify(payload) }),
  updateProfile: (payload) =>
    apiFetch('/auth/profile', { method: 'PATCH', body: JSON.stringify(payload) }),
  previewTriage: (payload) =>
    apiFetch('/complaints/preview', { method: 'POST', body: JSON.stringify(payload) }),
  transcribeAudio: (wavBlob, language = 'auto') => {
    const fd = new FormData();
    fd.append('audio', wavBlob, 'voice.wav');
    fd.append('language', language);
    return apiFetch('/transcribe', { method: 'POST', body: fd });
  },
  submitComplaint: (formData) =>
    apiFetch('/complaints', { method: 'POST', body: formData }),
  listComplaints: (needsReviewOnly = false) =>
    apiFetch(`/complaints${needsReviewOnly ? '?needs_review=true' : ''}`),
  getComplaint: (ticketNo) =>
    apiFetch(`/complaints/${encodeURIComponent(ticketNo)}`),
  getQueue: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== '' && v !== 'All')
    ).toString();
    return apiFetch(`/queue${qs ? `?${qs}` : ''}`);
  },
  getPois: () => apiFetch('/pois'),
  confirmReview: (ticketNo, department_code) =>
    apiFetch(`/complaints/${encodeURIComponent(ticketNo)}/review`, {
      method: 'PATCH',
      body: JSON.stringify({ department_code }),
    }),
};
