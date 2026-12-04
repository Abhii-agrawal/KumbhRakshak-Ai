import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError, api, clearSession, loadSession, login, onUnauthorized, request } from './api';

const jsonResponse = (status, body) =>
  Promise.resolve(new Response(body === undefined ? '' : JSON.stringify(body), { status }));

describe('api client', () => {
  beforeEach(() => {
    clearSession();
    vi.stubGlobal('fetch', vi.fn());
  });
  afterEach(() => vi.unstubAllGlobals());

  it('stores the session on login and sends the bearer token', async () => {
    fetch.mockReturnValueOnce(
      jsonResponse(200, { access_token: 'tok', expires_in: 60, user: { username: 'op', role: 'operator' } })
    );
    const session = await login('op', 'pw');
    expect(session.user.username).toBe('op');
    expect(loadSession().token).toBe('tok');

    fetch.mockReturnValueOnce(jsonResponse(200, { sectors: [] }));
    await api.telemetry();
    const [url, init] = fetch.mock.calls[1];
    expect(url).toBe('/api/kumbh-live-telemetry');
    expect(init.headers.Authorization).toBe('Bearer tok');
  });

  it('drops expired sessions', () => {
    sessionStorage.setItem('kr.session', JSON.stringify({ token: 't', expiresAt: Date.now() - 1 }));
    expect(loadSession()).toBeNull();
  });

  it('clears the session and notifies listeners on 401', async () => {
    sessionStorage.setItem('kr.session', JSON.stringify({ token: 't', expiresAt: Date.now() + 60000 }));
    const listener = vi.fn();
    const unsubscribe = onUnauthorized(listener);
    fetch.mockReturnValueOnce(jsonResponse(401, { detail: 'Not authenticated' }));
    await expect(api.telemetry()).rejects.toMatchObject({ status: 401, message: 'Not authenticated' });
    expect(listener).toHaveBeenCalledOnce();
    expect(loadSession()).toBeNull();
    unsubscribe();
  });

  it('formats validation errors', async () => {
    fetch.mockReturnValueOnce(
      jsonResponse(422, { detail: [{ loc: ['body', 'contact_phone'], msg: 'String should match pattern' }] })
    );
    await expect(request('/api/missing-persons', { method: 'POST', body: {} })).rejects.toThrow(
      'contact_phone: String should match pattern'
    );
  });

  it('reports network failures clearly', async () => {
    fetch.mockRejectedValueOnce(new TypeError('Failed to fetch'));
    const err = await api.telemetry().catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(0);
  });

  it('builds search query strings without empty params', async () => {
    fetch.mockImplementation(() => jsonResponse(200, []));
    await api.searchMissingPersons('', undefined);
    await api.searchMissingPersons('ram', 'missing');
    expect(fetch.mock.calls[0][0]).toBe('/api/missing-persons');
    expect(fetch.mock.calls[1][0]).toBe('/api/missing-persons?q=ram&status=missing');
  });
});
