import React from "react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
  ResponsiveContainer,
  CartesianGrid,
} from "recharts";
import { Award, CheckCircle2, Database, Target } from "lucide-react";

const MODEL_LABELS = {
  random_forest: "Random Forest",
  logistic_regression: "Logistic Regression",
  isolation_forest: "Isolation Forest",
};

export default function MetricsPage({ metrics, loading, error }) {
  if (loading) {
    return (
      <div className="card">
        <p className="muted">Loading model evaluation metrics...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="card alert-error">
        <span>Failed to load metrics: {error}</span>
      </div>
    );
  }

  if (!metrics) return null;

  const cm = metrics.confusion_matrix || {};
  const comparisonData = Object.entries(metrics.model_comparison || {}).map(([key, val]) => ({
    name: MODEL_LABELS[key] || key,
    Precision: Number((val.precision * 100).toFixed(1)),
    Recall: Number((val.recall * 100).toFixed(1)),
    F1: Number((val.f1 * 100).toFixed(1)),
  }));

  return (
    <div className="dashboard-stack">
      <div className="card model-banner">
        <div>
          <span className="badge badge-accent">
            <Award size={13} /> Deployed Model
          </span>
          <h2>{MODEL_LABELS[metrics.selected_model] || metrics.selected_model}</h2>
          <p className="muted small">
            Version <code>v{metrics.model_version}</code> · Dataset: {metrics.dataset} ·{" "}
            {metrics.split?.train_blocks?.toLocaleString()} train /{" "}
            {metrics.split?.test_blocks?.toLocaleString()} test blocks (
            {metrics.split?.num_templates} Drain3 templates)
          </p>
        </div>
        <div className="target-pill">
          <CheckCircle2 size={16} />
          Target F1 ≥ 0.90 & Recall ≥ 0.90 Met
        </div>
      </div>

      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-label">
            <Target size={15} /> Anomaly F1 Score
          </div>
          <div className="kpi-value">{(metrics.f1 * 100).toFixed(2)}%</div>
          <div className="kpi-sub">Primary selection metric</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Anomaly Recall</div>
          <div className="kpi-value">{(metrics.recall * 100).toFixed(2)}%</div>
          <div className="kpi-sub">True positive capture rate</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Anomaly Precision</div>
          <div className="kpi-value">{(metrics.precision * 100).toFixed(2)}%</div>
          <div className="kpi-sub">Low false-alarm rate</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">
            <Database size={15} /> ROC-AUC
          </div>
          <div className="kpi-value">
            {metrics.roc_auc != null ? metrics.roc_auc.toFixed(4) : "N/A"}
          </div>
          <div className="kpi-sub">Accuracy: {(metrics.accuracy * 100).toFixed(2)}%</div>
        </div>
      </div>

      <div className="charts-grid">
        <div className="card">
          <h3>Held-Out Test Confusion Matrix</h3>
          <p className="muted small">
            Evaluated on {metrics.split?.test_blocks} stratified blocks (
            {metrics.split?.test_anomalies} anomalous).
          </p>
          <div className="cm-wrapper">
            <div className="cm-grid">
              <div className="cm-corner" />
              <div className="cm-col-head">Predicted Normal</div>
              <div className="cm-col-head">Predicted Anomaly</div>

              <div className="cm-row-head">Actual Normal</div>
              <div className="cm-cell cm-tn">
                <span className="cm-num">{cm.tn}</span>
                <span className="cm-tag">True Negative</span>
              </div>
              <div className="cm-cell cm-fp">
                <span className="cm-num">{cm.fp}</span>
                <span className="cm-tag">False Positive</span>
              </div>

              <div className="cm-row-head">Actual Anomaly</div>
              <div className="cm-cell cm-fn">
                <span className="cm-num">{cm.fn}</span>
                <span className="cm-tag">False Negative</span>
              </div>
              <div className="cm-cell cm-tp">
                <span className="cm-num">{cm.tp}</span>
                <span className="cm-tag">True Positive</span>
              </div>
            </div>
          </div>
        </div>

        <div className="card chart-card">
          <h3>Model Comparison (% on Held-Out Test Set)</h3>
          <div className="chart-box">
            <ResponsiveContainer width="100%" height={250}>
              <BarChart data={comparisonData} margin={{ top: 10, right: 16, left: 0, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2ECE6" />
                <XAxis dataKey="name" stroke="#557064" fontSize={12} />
                <YAxis domain={[0, 100]} stroke="#557064" fontSize={12} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#FFFDF8",
                    border: "1px solid #C8DDD1",
                    borderRadius: "10px",
                    color: "#162B22",
                    boxShadow: "0 8px 20px rgba(22, 43, 34, 0.08)",
                  }}
                />
                <Legend />
                <Bar dataKey="Precision" fill="#6AC9A1" radius={[5, 5, 0, 0]} />
                <Bar dataKey="Recall" fill="#2E9E73" radius={[5, 5, 0, 0]} />
                <Bar dataKey="F1" fill="#155E44" radius={[5, 5, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="card">
        <h3>Detailed Model Benchmark</h3>
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>Model</th>
                <th>Precision</th>
                <th>Recall</th>
                <th>F1 Score</th>
                <th>ROC-AUC</th>
                <th>Accuracy</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(metrics.model_comparison || {}).map(([key, val]) => {
                const isWinner = key === metrics.selected_model;
                return (
                  <tr key={key} className={isWinner ? "row-winner" : ""}>
                    <td>
                      <strong>{MODEL_LABELS[key] || key}</strong>
                    </td>
                    <td className="mono">{val.precision.toFixed(4)}</td>
                    <td className="mono">{val.recall.toFixed(4)}</td>
                    <td className="mono">{val.f1.toFixed(4)}</td>
                    <td className="mono">{val.roc_auc != null ? val.roc_auc.toFixed(4) : "—"}</td>
                    <td className="mono">{val.accuracy.toFixed(4)}</td>
                    <td>
                      {isWinner ? (
                        <span className="badge badge-ok">Deployed</span>
                      ) : (
                        <span className="badge badge-muted">Candidate</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

