import { useState, useRef, useCallback, useEffect } from 'react';
import { getHealth, chat, chatStream, getLangsmithStatus } from './api';
import DocumentManager from './DocumentManager';
import PhaseAnalysis from './PhaseAnalysis';
import ReportViewer from './ReportViewer';
import { IconDocuments, IconAnalysis, IconReport, IconChat, IconSend, IconDatabase, IconActivity, IconLayers } from './Icons';

const SESSIONS = ['default', 'fit-gap', 'abap', 'ricef', 'data-migration'];

const NAV_ITEMS = [
  { id: 'documents', label: 'Documents', Icon: IconDocuments },
  { id: 'analysis', label: 'Analysis', Icon: IconAnalysis },
  { id: 'report', label: 'Report', Icon: IconReport },
  { id: 'chat', label: 'Agent Chat', Icon: IconChat },
];

export default function App() {
  const [activePage, setActivePage] = useState('documents');
  const [health, setHealth] = useState(null);
  const [langsmith, setLangsmith] = useState(null);
  const [chatMessages, setChatMessages] = useState([]);
  const [query, setQuery] = useState('');
  const [sessionId, setSessionId] = useState('default');
  const [busy, setBusy] = useState(false);
  const [useStream, setUseStream] = useState(true);
  const chatLogRef = useRef(null);

  const refreshHealth = useCallback(async () => {
    try { const h = await getHealth(); setHealth(h); } catch { setHealth(null); }
    try { const ls = await getLangsmithStatus(); setLangsmith(ls); } catch { setLangsmith(null); }
  }, []);

  useEffect(() => { refreshHealth(); }, [refreshHealth]);
  useEffect(() => {
    if (chatLogRef.current) chatLogRef.current.scrollTop = chatLogRef.current.scrollHeight;
  }, [chatMessages]);

  // ── Chat ──────────────────────────────────────────────────────
  const sendQuery = async () => {
    const q = query.trim();
    if (!q || busy) return;
    setQuery(''); setBusy(true);
    setChatMessages(prev => [...prev, { role: 'user', content: q }]);

    if (useStream) {
      setChatMessages(prev => [...prev, { role: 'ai', content: '', streaming: true }]);
      let aiIdx = null;
      setChatMessages(prev => { aiIdx = prev.length - 1; return prev; });

      await chatStream(q, sessionId,
        (token) => {
          setChatMessages(prev => {
            const next = [...prev];
            if (next[aiIdx]) next[aiIdx] = { ...next[aiIdx], content: next[aiIdx].content + token };
            return next;
          });
        },
        () => {
          setChatMessages(prev => {
            const next = [...prev];
            if (next[aiIdx]) next[aiIdx] = { ...next[aiIdx], content: next[aiIdx].content + '\n\n[Searching documents...]\n' };
            return next;
          });
        },
        () => {},
        () => { setChatMessages(prev => { const next = [...prev]; if (next[aiIdx]) next[aiIdx] = { ...next[aiIdx], streaming: false }; return next; }); setBusy(false); },
        (err) => { setChatMessages(prev => [...prev.filter(m => !m.streaming), { role: 'error', content: `Error: ${err}` }]); setBusy(false); },
      );
    } else {
      try {
        const res = await chat(q, sessionId);
        if (res.detail) setChatMessages(prev => [...prev, { role: 'error', content: res.detail }]);
        else setChatMessages(prev => [...prev, { role: 'ai', content: res.answer }]);
      } catch (e) { setChatMessages(prev => [...prev, { role: 'error', content: `Request failed: ${e.message}` }]); }
      setBusy(false);
    }
  };

  const onKeyDown = (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendQuery(); } };

  // ── Sidebar ───────────────────────────────────────────────────
  const statusDotClass = health ? (health.ollama_connected ? 'ok' : 'err') : 'wait';
  const statusText = health
    ? (health.ollama_connected ? 'Connected' : 'Offline')
    : 'Checking...';

  return (
    <div className="app-layout">
      {/* Sidebar */}
      <aside className="sidebar">
        <div className="sidebar-brand">
          <div className="sidebar-logo"><IconLayers size={28} /></div>
          <h1>S4RUSH</h1>
          <p>ECC to S/4HANA Migration</p>
        </div>
        <nav className="sidebar-nav">
          {NAV_ITEMS.map(item => (
            <div
              key={item.id}
              className={`sidebar-nav-item ${activePage === item.id ? 'active' : ''}`}
              onClick={() => setActivePage(item.id)}
            >
              <span className="nav-icon"><item.Icon size={18} /></span>
              <span>{item.label}</span>
            </div>
          ))}
        </nav>
        <div className="sidebar-footer">
          <div className="flex-row mb-12">
            <span className={`status-dot ${statusDotClass}`}></span>
            <span>{statusText}</span>
          </div>
          {health && (
            <div style={{ lineHeight: 1.7 }}>
              <div>Model: {health.model}</div>
              <div>Embed: {health.embed_model}</div>
              <div>Chunks: {health.vector_store_chunks}</div>
              {langsmith && langsmith.tracing_enabled && (
                <div className="sidebar-info-section">
                  <div className="sidebar-info-title"><IconDatabase size={14} /> LangSmith Tracing</div>
                  <div>Project: {langsmith.project}</div>
                  <div style={{ fontSize: 10, color: '#6a7280' }}>smith.langchain.com</div>
                </div>
              )}
            </div>
          )}
        </div>
      </aside>

      {/* Main Content */}
      <main className="main-content">
        {activePage === 'documents' && <DocumentManager onRefresh={refreshHealth} />}
        {activePage === 'analysis' && <PhaseAnalysis />}
        {activePage === 'report' && <ReportViewer />}
        {activePage === 'chat' && (
          <div>
            <div className="page-header">
              <h2>Migration Agent Chat</h2>
              <p>Ask the deep agent about your SAP migration. It has access to uploaded documents via RAG and delegates to specialized subagents for analysis.</p>
            </div>
            <div className="card">
              <div className="card-body">
                <div className="flex-row flex-wrap gap-12 mb-12">
                  <label style={{ margin: 0 }}>Session
                    <select value={sessionId} onChange={e => setSessionId(e.target.value)}>
                      {SESSIONS.map(s => <option key={s} value={s}>{s}</option>)}
                    </select>
                  </label>
                  <label style={{ margin: 0, display: 'flex', alignItems: 'center', gap: 6 }}>
                    <input type="checkbox" checked={useStream} onChange={e => setUseStream(e.target.checked)} />
                    <span>Stream tokens</span>
                  </label>
                </div>
                <div className="chat-log" ref={chatLogRef}>
                  {chatMessages.length === 0 && (
                    <p className="muted text-center" style={{ padding: 24 }}>
                      Ask about your SAP migration — the deep agent will search documents and delegate to specialists.
                    </p>
                  )}
                  {chatMessages.map((m, i) => (
                    <div key={i} className={`msg msg-${m.role}`}>
                      <div className="msg-role">{m.role === 'user' ? 'You' : m.role === 'ai' ? 'S4RUSH Agent' : 'Error'}</div>
                      {m.content || (m.streaming ? '...' : '')}
                    </div>
                  ))}
                </div>
                <div className="chat-input-row">
                  <input type="text" placeholder="Ask the migration agent..." value={query}
                    onChange={e => setQuery(e.target.value)} onKeyDown={onKeyDown} disabled={busy} />
                  <button className="primary" onClick={sendQuery} disabled={busy || !query.trim()}>
                    {busy ? <><span className="spinner"></span> Working</> : <><IconSend size={16} /> Send</>}
                  </button>
                </div>
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}