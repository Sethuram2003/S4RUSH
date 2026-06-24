/* DocumentManager.jsx — upload, list, delete, and reset documents */
import { useState, useRef, useCallback, useEffect } from 'react';
import { getDocuments, uploadFile, uploadBatch, deleteDocument, resetAllDocuments, generateMockData } from './api';
import { IconUpload, IconTrash, IconRefresh, IconFile, IconDatabase, IconCheck, IconClose } from './Icons';

function FileTypeIcon({ type }) {
  const colorMap = {
    pdf: '#d93025', csv: '#1b7a3d', xlsx: '#1b6d3d', xls: '#1b6d3d',
    docx: '#2a5db5', doc: '#2a5db5', txt: '#6a7280', md: '#6a7280', json: '#6a7280',
  };
  const color = colorMap[type] || '#6a7280';
  return (
    <div className="doc-icon" style={{ background: color }}>
      <IconFile size={16} />
    </div>
  );
}

export default function DocumentManager({ onRefresh }) {
  const [documents, setDocuments] = useState({ total_chunks: 0, documents: [] });
  const [uploadMsg, setUploadMsg] = useState(null);
  const [mockMsg, setMockMsg] = useState(null);
  const [dragOver, setDragOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const [mockBusy, setMockBusy] = useState(false);
  const [confirmReset, setConfirmReset] = useState(false);
  const fileInputRef = useRef(null);

  const refreshDocs = useCallback(async () => {
    try { const d = await getDocuments(); setDocuments(d); } catch { /* ignore */ }
  }, []);

  useEffect(() => { refreshDocs(); }, [refreshDocs]);

  const handleFiles = async (files) => {
    setUploadMsg(null);
    if (!files || files.length === 0) return;
    setBusy(true);
    try {
      if (files.length === 1) {
        const res = await uploadFile(files[0]);
        setUploadMsg({ ok: res.chunks_indexed > 0, text: res.message });
      } else {
        const results = await uploadBatch(Array.from(files));
        const okCount = results.filter(r => r.chunks_indexed > 0).length;
        setUploadMsg({ ok: okCount > 0, text: `${okCount}/${results.length} files indexed successfully` });
      }
      refreshDocs();
      onRefresh?.();
    } catch (e) {
      setUploadMsg({ ok: false, text: `Upload failed: ${e.message}` });
    }
    setBusy(false);
  };

  const onFileInput = (e) => { handleFiles(e.target.files); e.target.value = ''; };
  const onDrop = (e) => { e.preventDefault(); setDragOver(false); handleFiles(e.dataTransfer.files); };

  const handleDelete = async (filename) => {
    try {
      await deleteDocument(filename);
      refreshDocs();
      onRefresh?.();
    } catch (e) { console.error('Delete failed:', e); }
  };

  const handleReset = async () => {
    setConfirmReset(false);
    try {
      await resetAllDocuments();
      refreshDocs();
      onRefresh?.();
      setUploadMsg({ ok: true, text: 'All documents cleared. Vector store reset.' });
    } catch (e) { console.error('Reset failed:', e); }
  };

  const handleMockData = async () => {
    setMockBusy(true);
    setMockMsg(null);
    try {
      const res = await generateMockData();
      setMockMsg({ ok: true, text: `Generated ${res.files_generated} mock files, indexed ${res.chunks_indexed} chunks.` });
      refreshDocs();
      onRefresh?.();
    } catch (e) {
      setMockMsg({ ok: false, text: `Failed: ${e.message}` });
    }
    setMockBusy(false);
  };

  return (
    <div>
      <div className="page-header">
        <h2>Document Management</h2>
        <p>Upload ECC system documentation, ABAP code exports, process docs, and simplification lists. All documents are vectorized and indexed for AI-powered analysis.</p>
      </div>

      {/* Mock Data Setup */}
      <div className="card">
        <div className="card-header">
          <IconDatabase size={18} />
          <h3>Quick Start: Generate Mock Data</h3>
        </div>
        <div className="card-body">
          <p className="muted" style={{ marginBottom: 12, fontSize: 13 }}>
            Generate a realistic mock ECC 6.0 system inventory (26 ABAP objects, 8 enhancements, 10 interfaces, 6 forms, process docs, simplification list) for testing. Files are parsed and vectorized automatically.
          </p>
          <div className="flex-row">
            <button className="primary" onClick={handleMockData} disabled={mockBusy}>
              {mockBusy ? <><span className="spinner"></span> Generating...</> : <><IconDatabase size={16} /> Generate Mock ECC Data</>}
            </button>
          </div>
          {mockMsg && <div className={`alert ${mockMsg.ok ? 'ok' : 'err'}`}>{mockMsg.text}</div>}
        </div>
      </div>

      {/* Upload Zone */}
      <div className="card">
        <div className="card-header">
          <IconUpload size={18} />
          <h3>Upload Documents</h3>
          <span className="muted" style={{ fontSize: 12, marginLeft: 'auto' }}>PDF, CSV, Excel, Word, TXT, Markdown, JSON</span>
        </div>
        <div className="card-body">
          <div
            className={`upload-zone ${dragOver ? 'dragover' : ''}`}
            onClick={() => fileInputRef.current?.click()}
            onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
            onDragLeave={() => setDragOver(false)}
            onDrop={onDrop}
          >
            <input ref={fileInputRef} type="file" multiple onChange={onFileInput} />
            <div className="upload-icon"><IconUpload size={36} /></div>
            <p className="upload-hint">{busy ? 'Uploading and vectorizing...' : 'Click or drag files here to upload'}</p>
            <p className="upload-formats">PDF, CSV, XLSX, DOCX, TXT, MD, JSON — files are chunked and embedded with Ollama nomic-embed-text</p>
          </div>
          {uploadMsg && <div className={`alert ${uploadMsg.ok ? 'ok' : 'err'}`}>{uploadMsg.text}</div>}
        </div>
      </div>

      {/* Document List */}
      <div className="card">
        <div className="card-header">
          <IconFile size={18} />
          <h3>Indexed Documents</h3>
          <span className="status-pill ok"><span className="status-dot ok"></span>{documents.total_chunks} chunks</span>
          <div style={{ marginLeft: 'auto' }} className="flex-row">
            <button className="sm" onClick={refreshDocs}><IconRefresh size={14} /> Refresh</button>
            {documents.documents.length > 0 && (
              confirmReset ? (
                <div className="flex-row" style={{ marginLeft: 8 }}>
                  <button className="danger sm" onClick={handleReset}><IconCheck size={14} /> Confirm</button>
                  <button className="sm" onClick={() => setConfirmReset(false)}><IconClose size={14} /> Cancel</button>
                </div>
              ) : (
                <button className="danger sm" style={{ marginLeft: 8 }} onClick={() => setConfirmReset(true)}><IconTrash size={14} /> Reset All</button>
              )
            )}
          </div>
        </div>
        <div className="card-body" style={{ padding: 0 }}>
          {documents.documents.length === 0 ? (
            <p className="muted text-center" style={{ padding: 24 }}>No documents uploaded yet. Generate mock data or upload files to get started.</p>
          ) : (
            <ul className="doc-list">
              {documents.documents.map((d) => (
                <li key={d.filename} className="doc-item">
                  <FileTypeIcon type={d.file_type} />
                  <span className="doc-name">{d.filename}</span>
                  <span className="doc-chunks">{d.chunk_count} chunks</span>
                  <span className="doc-actions">
                    <button className="danger tiny" onClick={() => handleDelete(d.filename)}><IconTrash size={12} /> Delete</button>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}