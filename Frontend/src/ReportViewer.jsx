/* ReportViewer.jsx — professional migration assessment report */
import { useState, useCallback } from 'react';
import { getReport } from './api';
import { IconReport, IconRefresh, IconAlert } from './Icons';

function Badge({ type }) {
  return <span className={`badge badge-${type}`}>{type.replace(/_/g, ' ')}</span>;
}

export default function ReportViewer() {
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const handleGenerate = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const r = await getReport();
      setReport(r);
    } catch (e) {
      setError(e.message);
    }
    setLoading(false);
  }, []);

  if (loading) {
    return (
      <div>
        <div className="page-header">
          <h2>Migration Assessment Report</h2>
          <p>Generating consultant-grade analysis report...</p>
        </div>
        <div className="card"><div className="card-body text-center" style={{ padding: 48 }}>
          <span className="spinner" style={{ width: 24, height: 24 }}></span>
          <p className="muted mt-12">Running all 4 analysis phases and assembling the consolidated report...</p>
        </div></div>
      </div>
    );
  }

  if (!report) {
    return (
      <div>
        <div className="page-header">
          <h2>Migration Assessment Report</h2>
          <p>Generate a complete migration assessment report — structured like a senior SAP migration consultant's deliverable with executive summary, detailed analysis, risk assessment, and prioritized recommendations.</p>
        </div>
        <div className="card"><div className="card-body text-center" style={{ padding: 48 }}>
          <p style={{ fontSize: 16, marginBottom: 16 }}>No report generated yet.</p>
          <p className="muted mb-24">The report runs all 4 analysis phases (Fit-Gap, Code Remediation, RICEF, Data Mapping) and consolidates them into a single professional document.</p>
          <button className="primary" onClick={handleGenerate}><IconReport size={16} /> Generate Report</button>
          {error && <div className="alert err mt-12">{error}</div>}
        </div></div>
      </div>
    );
  }

  const exec = report.executive_summary || {};
  const fg = report.fit_gap_analysis || {};
  const cr = report.code_remediation || {};
  const rf = report.ricef_classification || {};
  const dm = report.data_migration_mapping || {};
  const recs = report.recommendations || [];

  return (
    <div>
      <div className="page-header">
        <div className="flex-between">
          <div>
            <h2>Migration Assessment Report</h2>
            <p>{report.system_description} — Scope: {report.module_scope}</p>
          </div>
          <button className="primary" onClick={handleGenerate}><IconRefresh size={16} /> Regenerate Report</button>
        </div>
      </div>

      {/* Report Meta */}
      <div className="card">
        <div className="card-body">
          <div className="report-meta">
            <span><strong>Report ID:</strong> {report.report_id}</span>
            <span><strong>Generated:</strong> {report.generated_at}</span>
            <span><strong>System:</strong> {report.system_id}</span>
            <span><strong>Scope:</strong> {report.module_scope}</span>
          </div>
        </div>
      </div>

      {/* Executive Summary */}
      <div className="report-section">
        <h3>1. Executive Summary</h3>
        <div className="card">
          <div className="card-body">
            <p style={{ fontSize: 14, marginBottom: 16 }}>{exec.system_landscape}</p>

            <div className="stat-grid">
              <div className="stat-card primary"><div className="stat-value">{exec.gaps_identified}</div><div className="stat-label">Gaps Found</div></div>
              <div className="stat-card success"><div className="stat-value">{exec.gap_breakdown?.covered_out_of_box || 0}</div><div className="stat-label">Covered</div></div>
              <div className="stat-card warning"><div className="stat-value">{exec.gap_breakdown?.require_configuration || 0}</div><div className="stat-label">Config</div></div>
              <div className="stat-card danger"><div className="stat-value">{exec.gap_breakdown?.require_custom_development || 0}</div><div className="stat-label">Custom Dev</div></div>
              <div className="stat-card danger"><div className="stat-value">{exec.code_issues_found}</div><div className="stat-label">Code Issues</div></div>
              <div className="stat-card primary"><div className="stat-value">{exec.data_mappings}</div><div className="stat-label">Field Mappings</div></div>
            </div>

            <h4>Risk Assessment</h4>
            <div className="flex-row mb-12">
              <span className={`risk-badge ${exec.risk_level}`}>{exec.risk_level} RISK</span>
            </div>
            <ul style={{ marginLeft: 20, fontSize: 13, color: 'var(--text-secondary)' }}>
              {exec.risk_factors?.map((rf, i) => <li key={i} style={{ marginBottom: 4 }}>{rf}</li>)}
            </ul>

            <h4>Effort Estimate</h4>
            <div className="stat-grid">
              <div className="stat-card"><div className="stat-value">{exec.estimated_effort_weeks}</div><div className="stat-label">Weeks</div></div>
              <div className="stat-card"><div className="stat-value">{exec.estimated_timeline_months}</div><div className="stat-label">Months</div></div>
            </div>
          </div>
        </div>
      </div>

      {/* Fit-Gap Analysis */}
      <div className="report-section">
        <h3>2. Fit-Gap Analysis</h3>
        <div className="card">
          <div className="card-body">
            <p className="muted mb-12">{fg.overview}</p>
            {fg.module_summaries?.map((ms, i) => (
              <div key={i} style={{ marginBottom: 20 }}>
                <h4>{ms.module} — {ms.gap_count} gap(s)</h4>
                <div className="flex-row flex-wrap mb-12">
                  <span className="badge badge-keep">{ms.covered} covered</span>
                  <span className="badge badge-configuration">{ms.configuration} config</span>
                  <span className="badge badge-custom_development">{ms.custom_dev} custom dev</span>
                </div>
                <table className="tbl">
                  <thead><tr><th>Process</th><th>As-Is</th><th>To-Be</th><th>Classification</th><th>Effort</th><th>Recommendation</th></tr></thead>
                  <tbody>
                    {ms.processes?.map((p, j) => (
                      <tr key={j}>
                        <td><strong>{p.process}</strong></td>
                        <td>{p.as_is}</td>
                        <td>{p.to_be}</td>
                        <td><Badge type={p.classification} /></td>
                        <td>{p.effort}</td>
                        <td>{p.recommendation}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Code Remediation */}
      <div className="report-section">
        <h3>3. ABAP Code Remediation</h3>
        <div className="card">
          <div className="card-body">
            <div className="stat-grid">
              <div className="stat-card primary"><div className="stat-value">{cr.objects_analyzed}</div><div className="stat-label">Analyzed</div></div>
              <div className="stat-card danger"><div className="stat-value">{cr.total_issues}</div><div className="stat-label">Issues Found</div></div>
            </div>
            <p className="muted mb-12">{cr.summary}</p>
            {cr.by_issue_type?.map((type, i) => (
              <div key={i} style={{ marginBottom: 20 }}>
                <h4>{type.issue_type} ({type.count})</h4>
                <table className="tbl">
                  <thead><tr><th>Object</th><th>Affected</th><th>S/4HANA Replacement</th><th>Steps</th><th>Effort</th></tr></thead>
                  <tbody>
                    {type.items?.map((item, j) => (
                      <tr key={j}>
                        <td><strong>{item.object}</strong></td>
                        <td><code>{item.affected}</code></td>
                        <td>{item.replacement}</td>
                        <td>{item.steps}</td>
                        <td>{item.effort}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* RICEF */}
      <div className="report-section">
        <h3>4. RICEF Classification</h3>
        <div className="card">
          <div className="card-body">
            <div className="stat-grid">
              <div className="stat-card primary"><div className="stat-value">{rf.total_objects}</div><div className="stat-label">Total</div></div>
              <div className="stat-card success"><div className="stat-value">{rf.summary?.keep || 0}</div><div className="stat-label">Keep</div></div>
              <div className="stat-card warning"><div className="stat-value">{rf.summary?.modify || 0}</div><div className="stat-label">Modify</div></div>
              <div className="stat-card danger"><div className="stat-value">{rf.summary?.retire || 0}</div><div className="stat-label">Retire</div></div>
            </div>
            {rf.modify?.length > 0 && (
              <div style={{ marginBottom: 16 }}>
                <h4>Modify ({rf.modify.length})</h4>
                <table className="tbl">
                  <thead><tr><th>Object</th><th>Type</th><th>Confidence</th><th>Reasoning</th><th>Effort</th></tr></thead>
                  <tbody>
                    {rf.modify.map((item, i) => (
                      <tr key={i}>
                        <td><strong>{item.object}</strong></td>
                        <td>{item.type}</td>
                        <td>{(item.confidence * 100).toFixed(0)}%</td>
                        <td>{item.reasoning}</td>
                        <td>{item.effort || '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {rf.retire?.length > 0 && (
              <div style={{ marginBottom: 16 }}>
                <h4>Retire ({rf.retire.length})</h4>
                <table className="tbl">
                  <thead><tr><th>Object</th><th>Type</th><th>Confidence</th><th>Reasoning</th></tr></thead>
                  <tbody>
                    {rf.retire.map((item, i) => (
                      <tr key={i}>
                        <td><strong>{item.object}</strong></td>
                        <td>{item.type}</td>
                        <td>{(item.confidence * 100).toFixed(0)}%</td>
                        <td>{item.reasoning}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Data Migration */}
      <div className="report-section">
        <h3>5. Data Migration Mapping</h3>
        <div className="card">
          <div className="card-body">
            <p className="muted mb-12">{dm.coverage}</p>
            {dm.by_source_table?.map((tbl, i) => (
              <div key={i} style={{ marginBottom: 16 }}>
                <h4>{tbl.table} → S/4HANA ({tbl.field_count} fields)</h4>
                <table className="tbl">
                  <thead><tr><th>Source Field</th><th>Target Table</th><th>Target Field</th><th>Mapping Type</th><th>Transformation</th></tr></thead>
                  <tbody>
                    {tbl.mappings?.map((m, j) => (
                      <tr key={j}>
                        <td>{m.source_field}</td>
                        <td><code>{m.target_table}</code></td>
                        <td>{m.target_field}</td>
                        <td><Badge type={m.mapping_type} /></td>
                        <td>{m.transformation || <span className="muted">Direct</span>}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Recommendations */}
      <div className="report-section">
        <h3>6. Recommendations & Action Plan</h3>
        <div className="card">
          <div className="card-body">
            <ol className="recommendation-list">
              {recs.map((rec, i) => <li key={i}>{rec}</li>)}
            </ol>
          </div>
        </div>
      </div>
    </div>
  );
}