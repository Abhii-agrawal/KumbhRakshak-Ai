// Thin client for the KumbhRakshak API. The dashboard is served from the same origin
// as the API in production; in development Vite proxies /api to the backend.
const API_BASE = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '');
const TOKEN_KEY = 'kr.session';

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

const listeners = new Set();

/** Subscribe to session expiry (401 from the API). Returns an unsubscribe function. */
export function onUnauthorized(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function loadSession() {
  try {
    const raw = sessionStorage.getItem(TOKEN_KEY);
    if (!raw) return null;
    const session = JSON.parse(raw);
    if (!session?.token || !session?.expiresAt || session.expiresAt <= Date.now()) {
      sessionStorage.removeItem(TOKEN_KEY);
      return null;
    }
    return session;
  } catch {
    sessionStorage.removeItem(TOKEN_KEY);
    return null;
  }
}

function saveSession(session) {
  sessionStorage.setItem(TOKEN_KEY, JSON.stringify(session));
}

export function clearSession() {
  sessionStorage.removeItem(TOKEN_KEY);
}

function errorMessage(body, status) {
  const detail = body?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail) && detail.length) {
    return detail.map((d) => `${(d.loc || []).slice(1).join('.') || 'request'}: ${d.msg}`).join('; ');
  }
  return `Request failed (${status})`;
}

export async function request(path, { method = 'GET', body, signal, auth = true } = {}) {
  const headers = { Accept: 'application/json' };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (auth) {
    const session = loadSession();
    if (session) headers.Authorization = `Bearer ${session.token}`;
  }

  let res;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    });
  } catch (err) {
    if (err?.name === 'AbortError') throw err;
    throw new ApiError('Cannot reach the command center server', 0);
  }

  const text = await res.text();
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }

  if (res.status === 401 && auth) {
    clearSession();
    listeners.forEach((fn) => fn());
  }
  if (!res.ok) throw new ApiError(errorMessage(data, res.status), res.status);
  return data;
}

export async function login(username, password) {
  const data = await request('/api/auth/login', {
    method: 'POST',
    body: { username, password },
    auth: false,
  });
  const session = {
    token: data.access_token,
    expiresAt: Date.now() + data.expires_in * 1000,
    user: data.user,
  };
  saveSession(session);
  return session;
}

const qs = (params) => {
  const entries = Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== '');
  return entries.length ? `?${new URLSearchParams(entries)}` : '';
};

export const api = {
  telemetry: (signal) => request('/api/kumbh-live-telemetry', { signal }),
  dispatchAmbulance: (sectorId, incidentId) =>
    request('/api/dispatch-ambulance', {
      method: 'POST',
      body: { incident_sector_id: sectorId, ...(incidentId ? { incident_id: incidentId } : {}) },
    }),
  alerts: () => request('/api/alerts'),
  acknowledgeAlert: (id) => request(`/api/alerts/${id}/acknowledge`, { method: 'POST' }),
  searchMissingPersons: (q, status) => request(`/api/missing-persons${qs({ q, status })}`),
  reportMissingPerson: (payload) => request('/api/missing-persons', { method: 'POST', body: payload }),
  updateMissingPerson: (id, payload) => request(`/api/missing-persons/${id}`, { method: 'PATCH', body: payload }),
};

export const canOperate = (user) => user?.role === 'operator' || user?.role === 'admin';
