import { useEffect, useState } from 'react';
import { supabase } from './supabase';

export default function TelegramLink({ userId }) {
  const [state, setState] = useState(null);
  const [url, setUrl] = useState('');
  const [code, setCode] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function request(path, method='GET', body) {
    const { data: { session }, error } = await supabase.auth.getSession();
    if (error || !session || session.user.id !== userId) throw new Error('Sign in again.');
    const response = await fetch('/api/telegram' + path, { method, cache:'no-store', headers:{Authorization:`Bearer ${session.access_token}`, 'Content-Type':'application/json'}, ...(body ? {body:JSON.stringify(body)} : {}) });
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Telegram request failed.');
    return data;
  }
  useEffect(() => {
    let active=true;
    request('/status').then(data => {if(active) setState(data);}).catch(err => {if(active) setError(err.message);});
    return () => {active=false;};
  }, [userId]);
  async function action(kind) {
    if (busy) return;
    setBusy(true); setError('');
    try {
      if (kind==='issue') { const result=await request('/link','POST'); setUrl(result.url); setCode(''); setState({state:'pending'}); }
      else if (kind==='confirm') { setState(await request('/confirm','POST',{code:code.trim()})); setUrl(''); setCode(''); }
      else if (kind==='unlink') { if (!window.confirm('Disconnect or cancel this Telegram link?')) return; setState(await request('/link','DELETE')); setUrl(''); setCode(''); }
      else {const next=await request('/status'); setState(next); if (next.state==='linked' || next.state==='expired' || next.state==='unlinked') setUrl('');}
    } catch(err) {setError(err.message);} finally {setBusy(false);}
  }
  const linked=state?.state==='linked';
  return <section className="panel" style={{marginTop:24}}>
    <h2>Telegram</h2>
    <p className="muted">{linked ? 'Connected · Telegram ID '+state.telegram_id : 'Connect your own Telegram account. Financial commands are not enabled in this linking test.'}</p>
    {error && <p className="error-box" role="alert">{error}</p>}
    {!linked && <>
      <button className="primary-button" disabled={busy} onClick={()=>action('issue')}>Connect Telegram / New link</button>
      {url && <p><a href={url} target="_blank" rel="noopener noreferrer">Open Telegram and press Start</a> (expires in 5 minutes)</p>}
      {['pending','claimed'].includes(state?.state) && <form onSubmit={e=>{e.preventDefault();action('confirm');}}>
        <p className="muted">Enter the confirmation code received in your own private Telegram chat. Never use a code sent by another person.</p>
        <input aria-label="Telegram confirmation code" className="search-input" value={code} onChange={e=>setCode(e.target.value)} autoComplete="off" required pattern="[0-9a-fA-F]{16}" maxLength={16}/>
        <button className="primary-button" disabled={busy}>Confirm connection</button>
      </form>}
    </>}
    <div className="card-actions"><button className="secondary-button" disabled={busy} onClick={()=>action('refresh')}>Refresh status</button>
      {state && state.state!=='unlinked' && <button className="danger-button" disabled={busy} onClick={()=>action('unlink')}>{linked?'Disconnect Telegram':'Cancel connection'}</button>}
    </div>
  </section>;
}
