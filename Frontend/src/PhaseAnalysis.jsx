/* PhaseAnalysis.jsx — run and view migration analysis phases */
import { useState, useCallback, useEffect } from 'react';
import { runPhase, getAllResults, clearResults } from './api';
import { IconSearch, IconCode, IconList, IconMap, IconPlay, IconRefresh, IconCheck, IconAlert } from './Icons';

const PHASES = [
  { id: 'fit_gap', label: 'Fit-Gap Analysis', Icon: IconSearch, desc: 'Compare ECC As-Is processes against S/4HANA standard. Identify covered, configuration, and custom development gaps.' },
  { id: 'code_remediation', label: 'ABAP Code Remediation', Icon: IconCode, desc: 'Scan custom ABAP code for deprecated tables, obsolete function modules, and user-exits. Generate replacement recommendations.' },
  { id: 'ricef', label: 'RICEF Classification', Icon: IconList, desc: 'Classify all Reports, Interfaces, Conversions, Enhancements, and Forms as keep, modify, or retire.' },
  { id: 'data_mapping', label: 'Data Migration Mapping', Icon: IconMap, desc: 'Map ECC source table fields to S/4HANA target fields. Identify direct mappings, transformations, and deprecated fields.' },
];

const MODULES = ['ALL', 'FI', 'MM', 'SD', 'PP', 'HR', 'CO'];

function Badge({ type }) {
  return <span className={`badge badge-${type}`}>{type.replace(/_/g, ' ')}</span>;
}

function FitGapView({ data }) {
  if (!data?.gaps) return <p className="muted">No gaps data</p>;
  return (
    <div>
      <div className="stat-grid">
        <div className="stat-card"><div className="stat-value">{data.gaps.length}</div><div className="stat-label">Total Gaps</div></div>
        <div className="stat-card success"><div className="stat-value">{data.gaps.filter(g => g.gap_type === 'covered').length}</div><div className="stat-label">Covered</div></div>
        <div className="stat-card warning"><div className="stat-value">{data.gaps.filter(g => g.gap_type === 'configuration').length}</div><div className="stat-label">Configuration</div></div>
        <div className="stat-card danger"><div className="stat-value">{data.gaps.filter(g => g.gap_type === 'custom_development').length}</div><div className="stat-label">Custom Dev</div></div>
      </div>
      <p className="muted mb-12">{data.coverage_summary}</p>
      <table className="tbl">
        <thead><tr><th>Process</th><th>ECC As-Is</th><th>S/4HANA To-Be</th><th>Classification</th><th>Effort</th><th>Recommendation</th></tr></thead>
        <tbody>
          {data.gaps.map((g, i) => (
            <tr key={i}>
              <td><strong>{g.process}</strong></td><td>{g.ecc_as_is}</td><td>{g.s4hana_to_be}</td>
              <td><Badge type={g.gap_type} /></td><td>{g.estimated_effort}</td><td>{g.recommendation}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p style={{ marginTop: 12 }}><strong>Total Effort:</strong> {data.estimated_total_effort}</p>
    </div>
  );
}

function CodeRemediationView({ data }) {
  if (!data?.issues_found) return <p className="muted">No issues data</p>;
  const byType = data.issues_found.reduce((acc, i) => { acc[i.issue_type] = (acc[i.issue_type] || 0) + 1; return acc; }, {});
  return (
    <div>
      <div className="stat-grid">
        <div className="stat-card primary"><div className="stat-value">{data.objects_analyzed}</div><div className="stat-label">Analyzed</div></div>
        <div className="stat-card danger"><div className="stat-value">{data.issues_found.length}</div><div className="stat-label">Total Issues</div></div>
        {Object.entries(byType).map(([t, n]) => (
          <div key={t} className="stat-card"><div className="stat-value">{n}</div><div className="stat-label">{t.replace(/_/g, ' ')}</div></div>
        ))}
      </div>
      <p className="muted mb-12">{data.remediation_summary}</p>
      <table className="tbl">
        <thead><tr><th>Object</th><th>Issue Type</th><th>Affected</th><th>S/4HANA Replacement</th><th>Remediation Steps</th><th>Effort</th></tr></thead>
        <tbody>
          {data.issues_found.map((issue, i) => (
            <tr key={i}>
              <td><strong>{issue.object_name}</strong></td>
              <td><Badge type={issue.issue_type} /></td>
              <td><code>{issue.affected_object}</code></td>
              <td>{issue.s4hana_replacement}</td>
              <td>{issue.remediation_steps}</td>
              <td>{issue.effort_estimate}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function RICEFView({ data }) {
  if (!data?.items) return <p className="muted">No RICEF data</p>;
  const s = data.summary || {};
  return (
    <div>
      <div className="stat-grid">
        <div className="stat-card primary"><div className="stat-value">{data.total_objects}</div><div className="stat-label">Total Objects</div></div>
        <div className="stat-card success"><div className="stat-value">{s.keep || 0}</div><div className="stat-label">Keep</div></div>
        <div className="stat-card warning"><div className="stat-value">{s.modify || 0}</div><div className="stat-label">Modify</div></div>
        <div className="stat-card danger"><div className="stat-value">{s.retire || 0}</div><div className="stat-label">Retire</div></div>
      </div>
      <table className="tbl">
        <thead><tr><th>Object</th><th>Type</th><th>Decision</th><th>Confidence</th><th>Reasoning</th><th>Effort</th></tr></thead>
        <tbody>
          {data.items.map((item, i) => (
            <tr key={i}>
              <td><strong>{item.object_name}</strong></td>
              <td>{item.object_type}</td>
              <td><Badge type={item.decision} /></td>
              <td>{(item.confidence * 100).toFixed(0)}%</td>
              <td>{item.reasoning}</td>
              <td>{item.estimated_effort || '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function DataMappingView({ data }) {
  if (!data?.mappings) return <p className="muted">No mapping data</p>;
  return (
    <div>
      <div className="stat-grid">
        <div className="stat-card"><div className="stat-value">{data.source_tables?.length || 0}</div><div className="stat-label">Source Tables</div></div>
        <div className="stat-card"><div className="stat-value">{data.target_tables?.length || 0}</div><div className="stat-label">Target Tables</div></div>
        <div className="stat-card primary"><div className="stat-value">{data.mappings.length}</div><div className="stat-label">Field Mappings</div></div>
      </div>
      <p className="muted mb-12">{data.coverage}</p>
      <table className="tbl">
        <thead><tr><th>Source Table</th><th>Source Field</th><th>Target Table</th><th>Target Field</th><th>Mapping Type</th><th>Transformation Logic</th></tr></thead>
        <tbody>
          {data.mappings.map((m, i) => (
            <tr key={i}>
              <td><code>{m.source_table}</code></td><td>{m.source_field}</td>
              <td><code>{m.target_table}</code></td><td>{m.target_field}</td>
              <td><Badge type={m.mapping_type} /></td>
              <td>{m.transformation_logic || <span className="muted">Direct mapping</span>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const VIEWS = { fit_gap: FitGapView, code_remediation: CodeRemediationView, ricef: RICEFView, data_mapping: DataMappingView };

export default function PhaseAnalysis() {
  const [activeTab, setActiveTab] = useState('fit_gap');
  const [results, setResults] = useState({});
  const [running, setRunning] = useState(null);
  const [useMock, setUseMock] = useState(true);
  const [moduleFilter, setModuleFilter] = useState('ALL');

  const refreshResults = useCallback(async () => {
    try { const all = await getAllResults(); setResults(all); } catch { /* ignore */ }
  }, []);

  useEffect(() => { refreshResults(); }, [refreshResults]);

  const handleRun = async (phaseId) => {
    const mod = moduleFilter === 'ALL' ? null : moduleFilter;
    setRunning(phaseId);
    try {
      const result = await runPhase(phaseId, mod, useMock);
      setResults(prev => ({ ...prev, [`${phaseId}:${mod || 'all'}`]: result }));
    } catch (e) { console.error('Phase run failed:', e); }
    setRunning(null);
  };

  const handleRunAll = async () => {
    const mod = moduleFilter === 'ALL' ? null : moduleFilter;
    for (const p of PHASES) {
      setRunning(p.id);
      try {
        const result = await runPhase(p.id, mod, useMock);
        setResults(prev => ({ ...prev, [`${p.id}:${mod || 'all'}`]: result }));
      } catch (e) { console.error(`${p.id} failed:`, e); }
    }
    setRunning(null);
  };

  const handleClear = async () => {
    await clearResults();
    setResults({});
  };

  const currentResult = results[`${activeTab}:${moduleFilter === 'ALL' ? 'all' : moduleFilter}`];
  const View = VIEWS[activeTab];

  return (
    <div>
      <div className="page-header">
        <h2>Migration Analysis</h2>
        <p>Run AI-powered analysis phases to assess the ECC system. Each phase uses the deep agent with specialized subagents and RAG over uploaded documents.</p>
      </div>

      {/* Controls */}
      <div className="card">
        <div className="card-body">
          <div className="flex-row flex-wrap gap-12">
            <label style={{ margin: 0, display: 'flex', alignItems: 'center', gap: 6 }}>
              <input type="checkbox" checked={useMock} onChange={e => setUseMock(e.target.checked)} />
              <span>Mock mode (instant, no LLM)</span>
            </label>
            <label style={{ margin: 0 }}>Module
              <select value={moduleFilter} onChange={e => setModuleFilter(e.target.value)}>
                {MODULES.map(m => <option key={m} value={m}>{m}</option>)}
              </select>
            </label>
            <div style={{ marginLeft: 'auto' }}>
              <button className="primary" onClick={handleRunAll} disabled={running !== null}>
                {running ? <><span className="spinner"></span> Running</> : <><IconPlay size={14} /> Run All Phases</>}
              </button>
              <button onClick={handleClear} disabled={running !== null} style={{ marginLeft: 8 }}><IconRefresh size={14} /> Clear Results</button>
            </div>
          </div>
        </div>
      </div>

      {/* Phase cards */}
      <div className="phase-grid">
        {PHASES.map(p => {
          const key = `${p.id}:${moduleFilter === 'ALL' ? 'all' : moduleFilter}`;
          const res = results[key];
          return (
            <div key={p.id} className="phase-card">
              <div className="phase-card-header">
                <span className="phase-card-icon"><p.Icon size={20} /></span>
                <h3>{p.label}</h3>
              </div>
              <p className="phase-desc">{p.desc}</p>
              <div className="phase-footer">
                <button className="primary sm" onClick={() => handleRun(p.id)} disabled={running !== null}>
                  {running === p.id ? <><span className="spinner"></span> Running</> : <><IconPlay size={14} /> Run Analysis</>}
                </button>
                {res && <span className={`phase-status-badge ${res.status}`}>{res.status === 'completed' ? <IconCheck size={12} /> : res.status === 'failed' ? <IconAlert size={12} /> : null} {res.status}</span>}
              </div>
            </div>
          );
        })}
      </div>

      {/* Results tabs */}
      <div className="card">
        <div className="tabs" style={{ padding: '0 20px' }}>
          {PHASES.map(p => {
            const key = `${p.id}:${moduleFilter === 'ALL' ? 'all' : moduleFilter}`;
            const hasResult = !!results[key];
            return (
              <button key={p.id} className={`tab ${activeTab === p.id ? 'active' : ''}`} onClick={() => setActiveTab(p.id)}>
                {p.label}{hasResult && <span style={{ marginLeft: 4, fontSize: 10 }}>●</span>}
              </button>
            );
          })}
        </div>
        <div className="card-body">
          {currentResult ? (
            currentResult.status === 'completed' && currentResult.result ? (
              <View data={currentResult.result} />
            ) : currentResult.status === 'failed' ? (
              <div className="alert err">Error: {currentResult.error}</div>
            ) : (
              <p className="muted text-center" style={{ padding: 20 }}><span className="spinner"></span> Analysis running...</p>
            )
          ) : (
            <p className="muted text-center" style={{ padding: 24 }}>Run an analysis phase above to see results here.</p>
          )}
        </div>
      </div>
    </div>
  );
}