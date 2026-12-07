import { useCallback, useEffect, useRef, useState } from 'react';
import { supabase } from './supabase';

// A different account always gets a fresh component instance.
export default function TelegramLink({ userId }) {
  return <TelegramLinkPanel key={userId} userId={userId} />;
}

function TelegramLinkPanel({ userId }) {
  const storageKey = `bb-telegram-link-v2:${userId}`;
  const [attempt, setAttempt] = useState(() => {
    try { return JSON.parse(sessionStorage.getItem(storageKey) || 'null'); }
    catch { return null; }
  });
  const [state, setState] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const running = useRef(false);
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);

  const request = useCallback(async (path, method = 'GET', body, signal) => {
    const { data: { session }, error: authError } = await supabase.auth.getSession();
    if (authError || !session || session.user.id !== userId) throw new Error('Sign in again.');
    const response = await fetch('/api/telegram' + path, {
      method, signal, cache: 'no-store',
      headers: { Authorization: `Bearer ${session.access_token}`, 'Content-Type': 'application/json' },
      ...(body ? { body: JSON.stringify(body) } : {})
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Telegram request failed.');
    return data;
  }, [userId]);

  const remember = useCallback((value) => {
    setAttempt(value);
    try {
      if (value) sessionStorage.setItem(storageKey, JSON.stringify(value));
      else sessionStorage.removeItem(storageKey);
    } catch { /* The current tab can still finish using in-memory state. */ }
  }, [storageKey]);

  const acceptStatus = useCallback((next) => {
    setState(next);
    if (['linked', 'expired', 'unlinked'].includes(next.state)) remember(null);
  }, [remember]);

  // Poll only while an attempt is in progress; also refresh on return to the tab.
  const waiting = ['pending', 'claimed', 'approved'].includes(state?.state);
  useEffect(() => {
    if (busy) return;
    const controller = new AbortController();
    let stopped = false;
    let timer;
    let fetching = false;
    async function refresh() {
      if (stopped || fetching || running.current) return;
      fetching = true;
      clearTimeout(timer);
      try {
        const next = await request('/status', 'GET', undefined, controller.signal);
        if (!stopped && !running.current) { acceptStatus(next); setError(''); }
      } catch (err) {
        if (!stopped && !running.current && err.name !== 'AbortError') setError(err.message);
      } finally {
        fetching = false;
        if (!stopped && waiting) timer = setTimeout(refresh, 4000);
      }
    }
    refresh();
    const onReturn = () => { if (!document.hidden) refresh(); };
    window.addEventListener('focus', onReturn);
    document.addEventListener('visibilitychange', onReturn);
    return () => {
      stopped = true; clearTimeout(timer); controller.abort();
      window.removeEventListener('focus', onReturn);
      document.removeEventListener('visibilitychange', onReturn);
    };
  }, [busy, waiting, request, acceptStatus]);

  const matching = !!attempt && attempt.request_id === state?.request_id;
  const linked = state?.state === 'linked';
  async function action(kind) {
    if (running.current) return;
    if (kind === 'unlink' && !window.confirm(linked ? 'Disconnect this Telegram account?' : 'Cancel this connection request?')) return;
    if (kind === 'confirm' && (!matching || state?.state !== 'approved')) return;
    running.current = true; setBusy(true); setError('');
    try {
      if (kind === 'issue') {
        const next = await request('/link-v2', 'POST');
        if (!alive.current) return;
        remember(next);
        setState({ state: 'pending', request_id: next.request_id });
      } else if (kind === 'confirm') {
        const next = await request('/confirm-v2', 'POST', {
          request_id: attempt.request_id,
          browser_secret: attempt.browser_secret,
          telegram_id: state.telegram_id
        });
        if (alive.current) acceptStatus(next);
      } else if (kind === 'unlink') {
        const next = await request('/link', 'DELETE');
        if (alive.current) acceptStatus(next);
      } else {
        const next = await request('/status');
        if (alive.current) acceptStatus(next);
      }
    } catch (err) { if (alive.current) setError(err.message); }
    finally { running.current = false; if (alive.current) setBusy(false); }
  }

  return <section className="panel" style={{ marginTop: 24 }}>
    <h2>Telegram</h2>
    <div aria-live="polite">
      {linked ? <p className="muted">Connected · Telegram ID {state.telegram_id}</p> :
        <p className="muted">Connect your personal budget assistant. No confirmation code to copy.</p>}
      {!state && <p className="muted">Checking connection…</p>}
      {error && <p className="error-box" role="alert">{error}</p>}
      {!linked && state && <>
        {state.state === 'expired' && <p>This connection request expired. Create a new link.</p>}
        {(!waiting || !matching) && <button className="primary-button" disabled={busy} onClick={() => action('issue')}>
          {waiting || state.state === 'expired' ? 'Create a new link' : 'Connect Telegram'}
        </button>}
        {waiting && !matching && <p className="muted">This request was started in another tab or an older version. Start a new connection here.</p>}
        {matching && waiting && <div style={{ marginTop: 12 }}>
          <p><strong>Request reference:</strong> {attempt.request_id.slice(0, 8)}</p>
          {state.state === 'pending' && <>
            <p>Open Telegram, press Start and approve the connection within 5 minutes.</p>
            <a className="primary-button" style={{ display: 'inline-block', textDecoration: 'none' }} href={attempt.url} target="_blank" rel="noopener noreferrer">Open Telegram ↗</a>
          </>}
          {state.state === 'claimed' && <p>Waiting for you to tap Approve connection in your private Telegram chat.</p>}
          {state.state === 'approved' && <>
            <p><strong>Telegram approved the request.</strong></p>
            <p style={{ overflowWrap: 'anywhere' }}>Name: {state.telegram_name || 'Not provided'}<br />
              Username: {state.telegram_username ? '@' + state.telegram_username : 'Not set'}<br />
              Telegram ID: <strong>{state.telegram_id}</strong></p>
            <p>Only confirm if you personally tapped Approve in your Telegram chat and the Telegram ID and request reference match the bot message. Otherwise cancel.</p>
            <button className="primary-button" disabled={busy} onClick={() => action('confirm')}>Confirm connection</button>
          </>}
          {state.state !== 'approved' && <p className="muted">After approving, switch back to this browser tab. Do not use the bot’s Open Dashboard button for this step.</p>}
        </div>}
      </>}
    </div>
    <div className="card-actions" style={{ marginTop: 12 }}>
      <button className="secondary-button" disabled={busy} onClick={() => action('refresh')}>Refresh status</button>
      {state && state.state !== 'unlinked' && <button className="danger-button" disabled={busy} onClick={() => action('unlink')}>{linked ? 'Disconnect Telegram' : 'Cancel connection'}</button>}
    </div>
  </section>;
}
