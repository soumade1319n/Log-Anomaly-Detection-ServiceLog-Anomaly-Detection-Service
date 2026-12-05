import React, { useMemo, useState } from "react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  CartesianGrid,
} from "recharts";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  Clock,
  Layers,
  Search,
  ArrowUpDown,
} from "lucide-react";

const STATUS_COLORS = {
  Normal: "#10b981",
  Anomalous: "#ef4444",
};

export default function Dashboard({ result }) {
  const [filterMode, setFilterMode] = useState("flagged"); // "flagged" | "all"
  const [searchQuery, setSearchQuery] = useState("");
  const [sortField, setSortField] = useState("anomaly_score");
  const [sortDir, setSortDir] = useState("desc");

  const { summary, blocks, top_templates: topTemplates } = result;

  const pieData = useMemo(
    () => [
      { name: "Normal", value: summary.normal_blocks },
      { name: "Anomalous", value: summary.anomalous_blocks },
    ],
    [summary]
  );

  const templateChartData = useMemo(
    () =>
      topTemplates.slice(0, 8).map((t) => ({
        event_id: t.event_id,
        count: t.count,
        shortTemplate:
          t.template.length > 42 ? `${t.template.slice(0, 42)}...` : t.template,
      })),
    [topTemplates]
  );

  const filteredAndSortedBlocks = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const list = blocks.filter((b) => {
      if (filterMode === "flagged" && !b.is_anomaly) return false;
      if (q && !b.block_id.toLowerCase().includes(q)) return false;
      return true;
    });

    const sorted = [...list].sort((a, b) => {
      let cmp = 0;
      if (sortField === "block_id") {
        cmp = a.block_id.localeCompare(b.block_id);
      } else if (sortField === "label") {
        cmp = Number(a.is_anomaly) - Number(b.is_anomaly);
      } else if (sortField === "line_count") {
        cmp = a.line_count - b.line_count;
      } else {
        cmp = a.anomaly_score - b.anomaly_score;
      }
      return sortDir === "asc" ? cmp : -cmp;
    });
    return sorted;
  }, [blocks, filterMode, searchQuery, sortField, sortDir]);

  const toggleSort = (field) => {
    if (sortField === field) {
      setSortDir((prev) => (prev === "asc" ? "desc" : "asc"));
    } else {
      setSortField(field);
      setSortDir(field === "block_id" ? "asc" : "desc");
    }
  };

  const handleDownloadCsv = () => {
    const header = ["block_id", "label", "is_anomaly", "anomaly_score", "line_count", "event_counts"];
    const rows = blocks.map((b) => [
      b.block_id,
      b.label,
      String(b.is_anomaly),
      b.anomaly_score.toFixed(4),
      String(b.line_count),
      `"${JSON.stringify(b.event_counts).replace(/"/g, '""')}"`,
    ]);
    const csv = [header.join(","), ...rows.map((r) => r.join(","))].join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.setAttribute("download", "hdfs_anomaly_predictions.csv");
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  return (
    <div className="dashboard-stack">
      {/* KPI Summary Cards */}
      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-label">
            <Layers size={15} /> Total Blocks
          </div>
          <div className="kpi-value">{summary.total_blocks.toLocaleString()}</div>
          <div className="kpi-sub">
            {summary.parsed_lines.toLocaleString()} / {summary.total_lines.toLocaleString()} lines matched
          </div>
        </div>

        <div className="kpi-card kpi-ok">
          <div className="kpi-label">
            <CheckCircle2 size={15} /> Normal Blocks
          </div>
          <div className="kpi-value">{summary.normal_blocks.toLocaleString()}</div>
          <div className="kpi-sub">
            {summary.total_blocks > 0
              ? `${((summary.normal_blocks / summary.total_blocks) * 100).toFixed(1)}% of sessions`
              : "0%"}
          </div>
        </div>

        <div className="kpi-card kpi-danger">
          <div className="kpi-label">
            <AlertTriangle size={15} /> Anomalous Blocks
          </div>
          <div className="kpi-value">{summary.anomalous_blocks.toLocaleString()}</div>
          <div className="kpi-sub">
            {(summary.anomaly_rate * 100).toFixed(1)}% anomaly rate
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">
            <Clock size={15} /> Inference Latency
          </div>
          <div className="kpi-value">{summary.processing_time_ms.toFixed(1)} ms</div>
          <div className="kpi-sub">
            Model v{result.model_version} · {summary.unmatched_lines} unmatched
          </div>
        </div>
      </div>

      {/* Charts */}
      <div className="charts-grid">
        <div className="card chart-card">
          <h3>Normal vs. Anomalous Blocks</h3>
          <div className="chart-box">
            <ResponsiveContainer width="100%" height={240}>
              <PieChart>
                <Pie
                  data={pieData}
                  dataKey="value"
                  nameKey="name"
                  cx="50%"
                  cy="50%"
                  innerRadius={56}
                  outerRadius={88}
                  paddingAngle={3}
                  label={({ name, value }) => `${name}: ${value}`}
                >
                  {pieData.map((entry) => (
                    <Cell key={entry.name} fill={STATUS_COLORS[entry.name]} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0f172a",
                    border: "1px solid #334155",
                    borderRadius: "8px",
                    color: "#f8fafc",
                  }}
                />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card chart-card">
          <h3>Top Event Templates (Line Count)</h3>
          <div className="chart-box">
            <ResponsiveContainer width="100%" height={240}>
              <BarChart
                data={templateChartData}
                layout="vertical"
                margin={{ top: 4, right: 20, left: 10, bottom: 4 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis type="number" stroke="#94a3b8" fontSize={12} />
                <YAxis
                  type="category"
                  dataKey="event_id"
                  stroke="#94a3b8"
                  fontSize={12}
                  width={44}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0f172a",
                    border: "1px solid #334155",
                    borderRadius: "8px",
                    color: "#f8fafc",
                  }}
                  formatter={(val, _name, props) => [val, props.payload.shortTemplate]}
                />
                <Bar dataKey="count" fill="#38bdf8" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Block Predictions Table */}
      <div className="card">
        <div className="table-header">
          <div>
            <h3>Session Predictions by Block ID</h3>
            <p className="muted small">
              Showing {filteredAndSortedBlocks.length} of {blocks.length} blocks
            </p>
          </div>

          <div className="table-controls">
            <div className="segmented">
              <button
                type="button"
                className={filterMode === "flagged" ? "active" : ""}
                onClick={() => setFilterMode("flagged")}
              >
                Flagged Only ({summary.anomalous_blocks})
              </button>
              <button
                type="button"
                className={filterMode === "all" ? "active" : ""}
                onClick={() => setFilterMode("all")}
              >
                All Blocks ({summary.total_blocks})
              </button>
            </div>

            <div className="search-box">
              <Search size={14} />
              <input
                type="text"
                placeholder="Filter block ID..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
              />
            </div>

            <button
              type="button"
              className="btn btn-secondary"
              onClick={handleDownloadCsv}
              disabled={blocks.length === 0}
            >
              <Download size={15} />
              Download CSV
            </button>
          </div>
        </div>

        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>
                  <button type="button" className="sort-btn" onClick={() => toggleSort("block_id")}>
                    Block ID <ArrowUpDown size={13} />
                  </button>
                </th>
                <th>
                  <button type="button" className="sort-btn" onClick={() => toggleSort("label")}>
                    Prediction <ArrowUpDown size={13} />
                  </button>
                </th>
                <th>
                  <button
                    type="button"
                    className="sort-btn"
                    onClick={() => toggleSort("anomaly_score")}
                  >
                    Anomaly Score <ArrowUpDown size={13} />
                  </button>
                </th>
                <th>
                  <button type="button" className="sort-btn" onClick={() => toggleSort("line_count")}>
                    Lines <ArrowUpDown size={13} />
                  </button>
                </th>
                <th>Event Vector Summary</th>
              </tr>
            </thead>
            <tbody>
              {filteredAndSortedBlocks.length === 0 ? (
                <tr>
                  <td colSpan={5} className="empty-cell">
                    {filterMode === "flagged" && summary.anomalous_blocks === 0
                      ? "No anomalous blocks detected. Switch to 'All Blocks' to inspect normal sessions."
                      : "No matching block sessions found."}
                  </td>
                </tr>
              ) : (
                filteredAndSortedBlocks.map((b) => (
                  <tr key={b.block_id} className={b.is_anomaly ? "row-anomaly" : ""}>
                    <td className="mono">{b.block_id}</td>
                    <td>
                      <span className={`badge ${b.is_anomaly ? "badge-danger" : "badge-ok"}`}>
                        {b.is_anomaly ? "Anomalous" : "Normal"}
                      </span>
                    </td>
                    <td>
                      <div className="score-cell">
                        <div className="score-bar-track">
                          <div
                            className={`score-bar-fill ${b.is_anomaly ? "fill-danger" : "fill-ok"}`}
                            style={{ width: `${Math.round(b.anomaly_score * 100)}%` }}
                          />
                        </div>
                        <span className="mono">{(b.anomaly_score * 100).toFixed(1)}%</span>
                      </div>
                    </td>
                    <td className="mono">{b.line_count}</td>
                    <td className="events-cell">
                      {Object.entries(b.event_counts).map(([eid, cnt]) => (
                        <span key={eid} className="event-chip">
                          {eid}: {cnt}
                        </span>
                      ))}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Top Event Templates */}
      <div className="card">
        <h3>Top Drain3 Event Templates</h3>
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>Event ID</th>
                <th>Drain3 Template Pattern</th>
                <th>Occurrences</th>
              </tr>
            </thead>
            <tbody>
              {topTemplates.map((t) => (
                <tr key={t.event_id}>
                  <td className="mono">{t.event_id}</td>
                  <td className="mono template-text">{t.template}</td>
                  <td className="mono">{t.count.toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

