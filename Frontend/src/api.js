const API = '/api';

// ── Health ──────────────────────────────────────────────────────

export async function getHealth() {
  const r = await fetch(`${API}/health`);
  if (!r.ok) throw new Error('Health check failed');
  return r.json();
}

// ── Documents ───────────────────────────────────────────────────

export async function getDocuments() {
  const r = await fetch(`${API}/documents`);
  if (!r.ok) throw new Error('Failed to list documents');
  return r.json();
}

export async function uploadFile(file) {
  const fd = new FormData();
  fd.append('file', file);
  const r = await fetch(`${API}/upload`, { method: 'POST', body: fd });
  return r.json();
}

export async function uploadBatch(files) {
  const fd = new FormData();
  for (const f of files) fd.append('files', f);
  const r = await fetch(`${API}/upload/batch`, { method: 'POST', body: fd });
  return r.json();
}

export async function deleteDocument(filename) {
  const r = await fetch(`${API}/documents/${encodeURIComponent(filename)}`, { method: 'DELETE' });
  return r.json();
}

export async function resetAllDocuments() {
  const r = await fetch(`${API}/documents/reset`, { method: 'POST' });
  return r.json();
}

// ── Chat ────────────────────────────────────────────────────────

export async function chat(query, sessionId) {
  const r = await fetch(`${API}/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ query, session_id: sessionId }),
  });
  return r.json();
}

export async function chatStream(query, sessionId, onToken, onToolStart, onToolEnd, onDone, onError) {
  const r = await fetch(`${API}/chat/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ query, session_id: sessionId }),
  });
  if (!r.ok) { const err = await r.text(); onError(err); return; }
  const reader = r.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split('\n');
    buffer = lines.pop() || '';
    for (const line of lines) {
      if (!line.startsWith('data: ')) continue;
      try {
        const p = JSON.parse(line.slice(6).trim());
        if (p.event === 'token') onToken(p.content);
        else if (p.event === 'tool_start') onToolStart(p.tool);
        else if (p.event === 'tool_end') onToolEnd(p.tool, p.preview);
        else if (p.event === 'done') onDone();
        else if (p.event === 'error') onError(p.message);
      } catch { /* skip */ }
    }
  }
  onDone();
}

// ── Phase Analysis ──────────────────────────────────────────────

export async function runPhase(phase, module = null, useMock = true) {
  const r = await fetch(`${API}/phases/run`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ phase, module, use_mock_data: useMock }),
  });
  return r.json();
}

export async function getAllResults() {
  const r = await fetch(`${API}/phases/results`);
  return r.json();
}

export async function clearResults() {
  const r = await fetch(`${API}/phases/results`, { method: 'DELETE' });
  return r.json();
}

// ── Report ──────────────────────────────────────────────────────

export async function getReport() {
  const r = await fetch(`${API}/report/`);
  return r.json();
}

// ── LangSmith Status ────────────────────────────────────────────

export async function getLangsmithStatus() {
  const r = await fetch(`${API}/langsmith-status`);
  return r.json();
}

// ── Mock Data ───────────────────────────────────────────────────

export async function generateMockData() {
  const r = await fetch(`${API}/mock-data/generate`, { method: 'POST' });
  return r.json();
}

export async function previewMockData() {
  const r = await fetch(`${API}/mock-data/preview`);
  return r.json();
}