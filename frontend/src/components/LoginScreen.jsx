import { useState } from 'react';
import { Loader2, Lock, ShieldCheck } from 'lucide-react';
import { login } from '../lib/api';

export const LoginScreen = ({ onLoggedIn, notice }) => {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const session = await login(username.trim(), password);
      setPassword('');
      onLoggedIn(session);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#070B13] text-slate-100 flex items-center justify-center p-4">
      <form
        onSubmit={handleSubmit}
        className="w-full max-w-sm bg-[#0D131F] border border-slate-700/80 rounded-3xl p-7 shadow-2xl space-y-5"
      >
        <div className="flex items-center space-x-3">
          <div className="w-11 h-11 rounded-2xl bg-gradient-to-tr from-orange-500 to-amber-500 flex items-center justify-center shadow-lg shadow-orange-600/30">
            <ShieldCheck className="w-6 h-6 text-white" />
          </div>
          <div>
            <h1 className="text-base font-bold tracking-tight">KumbhRakshak AI</h1>
            <p className="text-[11px] text-slate-400">Command Center operator sign-in</p>
          </div>
        </div>

        {notice && !error && (
          <div className="p-2.5 rounded-xl bg-amber-950/60 border border-amber-500/40 text-amber-200 text-xs">{notice}</div>
        )}

        <div className="space-y-1">
          <label htmlFor="username" className="block text-xs font-semibold text-slate-400">
            Username
          </label>
          <input
            id="username"
            autoComplete="username"
            required
            autoFocus
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2.5 text-sm text-slate-100 focus:outline-none focus:border-orange-500"
          />
        </div>
        <div className="space-y-1">
          <label htmlFor="password" className="block text-xs font-semibold text-slate-400">
            Password
          </label>
          <input
            id="password"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2.5 text-sm text-slate-100 focus:outline-none focus:border-orange-500"
          />
        </div>

        {error && (
          <div role="alert" className="p-2.5 rounded-xl bg-red-950/70 border border-red-500/50 text-red-300 text-xs">
            {error}
          </div>
        )}

        <button
          type="submit"
          disabled={loading}
          className="w-full py-2.5 rounded-xl bg-gradient-to-r from-orange-600 to-amber-600 hover:from-orange-500 hover:to-amber-500 text-white font-bold text-xs uppercase tracking-wider flex items-center justify-center space-x-2 disabled:opacity-50"
        >
          {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Lock className="w-4 h-4" />}
          <span>{loading ? 'Signing in...' : 'Sign in'}</span>
        </button>
      </form>
    </div>
  );
};

export default LoginScreen;
