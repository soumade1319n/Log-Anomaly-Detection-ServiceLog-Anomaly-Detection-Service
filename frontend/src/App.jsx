import React, { useEffect, useState } from "react";
import { Activity, BarChart3, ShieldAlert } from "lucide-react";
import { fetchHealth, fetchMetrics, predictFile, predictLines } from "./api/client";
import UploadPanel from "./components/UploadPanel";
import Dashboard from "./components/Dashboard";
import MetricsPage from "./components/MetricsPage";

export default function App() {
  const [activeTab, setActiveTab] = useState("analyzer"); // "analyzer" | "metrics"
  const [health, setHealth] = useState(null);
  const [healthError, setHealthError] = useState(false);

  const [result, setResult] = useState(null);
  const [predictLoading, setPredictLoading] = useState(false);
  const [predictError, setPredictError] = useState("");

  const [metrics, setMetrics] = useState(null);
  const [metricsLoading, setMetricsLoading] = useState(false);
  const [metricsError, setMetricsError] = useState("");

  useEffect(() => {
    fetchHealth()
      .then((data) => {
        setHealth(data);
        setHealthError(false);
      })
      .catch(() => {
        setHealthError(true);
      });
  }, []);

  useEffect(() => {
    if (activeTab === "metrics" && !metrics && !metricsLoading) {
      setMetricsLoading(true);
      fetchMetrics()
        .then((data) => {
          setMetrics(data);
          setMetricsError("");
        })
        .catch((err) => {
          setMetricsError(err.message || "Unable to fetch model metrics");
        })
        .finally(() => setMetricsLoading(false));
    }
  }, [activeTab, metrics, metricsLoading]);

  const handlePredictFile = async (file) => {
    setPredictLoading(true);
    setPredictError("");
    try {
      const data = await predictFile(file);
      setResult(data);
    } catch (err) {
      setPredictError(err.message || "Prediction failed");
    } finally {
      setPredictLoading(false);
    }
  };

  const handlePredictLines = async (lines) => {
    setPredictLoading(true);
    setPredictError("");
    try {
      const data = await predictLines(lines);
      setResult(data);
    } catch (err) {
      setPredictError(err.message || "Prediction failed");
    } finally {
      setPredictLoading(false);
    }
  };

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand">
            <div className="brand-icon">
              <ShieldAlert size={22} />
            </div>
            <div>
              <h1>LogGuard</h1>
              <span className="brand-sub">HDFS Log Anomaly Detection Service</span>
            </div>
          </div>

          <nav className="nav-tabs" aria-label="Primary navigation">
            <button
              type="button"
              className={`nav-tab ${activeTab === "analyzer" ? "active" : ""}`}
              onClick={() => setActiveTab("analyzer")}
            >
              <Activity size={15} />
              Log Analyzer
            </button>
            <button
              type="button"
              className={`nav-tab ${activeTab === "metrics" ? "active" : ""}`}
              onClick={() => setActiveTab("metrics")}
            >
              <BarChart3 size={15} />
              Model Metrics
            </button>
          </nav>

          <div className="health-pill" title="Backend API /health status">
            <span className={`dot ${health ? "dot-ok" : healthError ? "dot-err" : "dot-wait"}`} />
            {health ? (
              <span>
                API OK · v{health.model_version} ({health.templates_loaded} templates)
              </span>
            ) : healthError ? (
              <span>API waking up / offline</span>
            ) : (
              <span>Checking API...</span>
            )}
          </div>
        </div>
      </header>

      <main className="main-content">
        {activeTab === "analyzer" ? (
          <>
            <UploadPanel
              onPredictFile={handlePredictFile}
              onPredictLines={handlePredictLines}
              loading={predictLoading}
              error={predictError}
            />
            {result ? (
              <Dashboard result={result} />
            ) : (
              <section className="card empty-hero">
                <h3>Ready to detect failing HDFS block sessions</h3>
                <p className="muted">
                  Upload a <code>.log</code> / <code>.txt</code> file, paste raw log lines, or click{" "}
                  <strong>Use sample log</strong> above to see Drain3 template parsing and Random
                  Forest anomaly scoring in action.
                </p>
              </section>
            )}
          </>
        ) : (
          <MetricsPage metrics={metrics} loading={metricsLoading} error={metricsError} />
        )}
      </main>

      <footer className="footer">
        <span>
          Drain3 Template Miner + Scikit-Learn Random Forest · Stateless scoring (no logs stored)
        </span>
      </footer>
    </div>
  );
}

