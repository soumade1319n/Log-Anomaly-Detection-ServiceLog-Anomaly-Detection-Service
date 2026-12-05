import React, { useRef, useState } from "react";
import { Upload, FileText, Play, Sparkles, AlertCircle, Trash2 } from "lucide-react";
import { SAMPLE_HDFS_LOG } from "../data/sampleLog";

const MAX_BYTES = 20 * 1024 * 1024;
const ALLOWED_EXTS = [".log", ".txt"];

export default function UploadPanel({ onPredictFile, onPredictLines, loading, error }) {
  const [mode, setMode] = useState("upload"); // "upload" | "paste"
  const [dragActive, setDragActive] = useState(false);
  const [selectedFile, setSelectedFile] = useState(null);
  const [pasteText, setPasteText] = useState("");
  const [localError, setLocalError] = useState("");
  const fileInputRef = useRef(null);

  const validateFile = (file) => {
    const name = file.name.toLowerCase();
    if (!ALLOWED_EXTS.some((ext) => name.endsWith(ext))) {
      return "Unsupported file type. Please choose a .log or .txt file.";
    }
    if (file.size === 0) {
      return "The selected file is empty.";
    }
    if (file.size > MAX_BYTES) {
      return `File size (${(file.size / (1024 * 1024)).toFixed(2)} MB) exceeds the 20 MB limit.`;
    }
    return "";
  };

  const handleFileChosen = (file) => {
    if (!file) return;
    const err = validateFile(file);
    if (err) {
      setLocalError(err);
      setSelectedFile(null);
      return;
    }
    setLocalError("");
    setSelectedFile(file);
  };

  const handleDrop = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      handleFileChosen(e.dataTransfer.files[0]);
    }
  };

  const handleAnalyzeFile = () => {
    if (!selectedFile) {
      setLocalError("Please select a .log or .txt file first.");
      return;
    }
    setLocalError("");
    onPredictFile(selectedFile);
  };

  const handleAnalyzePaste = () => {
    const lines = pasteText
      .split(/\r?\n/)
      .map((l) => l.trimEnd())
      .filter((l) => l.trim().length > 0);
    if (lines.length === 0) {
      setLocalError("Paste at least one HDFS log line to analyze.");
      return;
    }
    const byteSize = new Blob([pasteText]).size;
    if (byteSize > MAX_BYTES) {
      setLocalError("Pasted log text exceeds the 20 MB limit.");
      return;
    }
    setLocalError("");
    onPredictLines(lines);
  };

  const handleUseSample = () => {
    setLocalError("");
    const lines = SAMPLE_HDFS_LOG.split(/\r?\n/).filter((l) => l.trim().length > 0);
    setPasteText(SAMPLE_HDFS_LOG);
    setMode("paste");
    onPredictLines(lines);
  };

  const displayError = localError || error;

  return (
    <section className="card upload-card">
      <div className="upload-header">
        <div>
          <h2>Analyze Server Logs</h2>
          <p className="muted">
            Upload an HDFS-format log file (<code>.log</code> / <code>.txt</code>, up to 20 MB) or
            paste log lines. Logs are scored in memory and never stored.
          </p>
        </div>
        <button
          type="button"
          className="btn btn-accent"
          onClick={handleUseSample}
          disabled={loading}
        >
          <Sparkles size={16} />
          Use sample log
        </button>
      </div>

      <div className="mode-tabs">
        <button
          type="button"
          className={`mode-tab ${mode === "upload" ? "active" : ""}`}
          onClick={() => {
            setMode("upload");
            setLocalError("");
          }}
        >
          <Upload size={15} />
          Upload File
        </button>
        <button
          type="button"
          className={`mode-tab ${mode === "paste" ? "active" : ""}`}
          onClick={() => {
            setMode("paste");
            setLocalError("");
          }}
        >
          <FileText size={15} />
          Paste Log Lines
        </button>
      </div>

      {mode === "upload" ? (
        <div className="upload-body">
          <div
            className={`dropzone ${dragActive ? "drag-active" : ""}`}
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={handleDrop}
            onClick={() => fileInputRef.current?.click()}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") fileInputRef.current?.click();
            }}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".log,.txt,text/plain"
              className="hidden-input"
              onChange={(e) => handleFileChosen(e.target.files?.[0])}
            />
            <Upload size={28} className="drop-icon" />
            {selectedFile ? (
              <div className="selected-file">
                <strong>{selectedFile.name}</strong>
                <span>{(selectedFile.size / 1024).toFixed(1)} KB ready to score</span>
              </div>
            ) : (
              <div>
                <strong>Drop your .log or .txt file here</strong>
                <p className="muted small">or click to browse from your machine (max 20 MB)</p>
              </div>
            )}
          </div>

          <div className="action-row">
            {selectedFile && (
              <button
                type="button"
                className="btn btn-ghost"
                onClick={() => setSelectedFile(null)}
                disabled={loading}
              >
                <Trash2 size={15} />
                Clear
              </button>
            )}
            <button
              type="button"
              className="btn btn-primary"
              onClick={handleAnalyzeFile}
              disabled={loading || !selectedFile}
            >
              <Play size={15} />
              {loading ? "Scoring blocks..." : "Run Anomaly Detection"}
            </button>
          </div>
        </div>
      ) : (
        <div className="paste-body">
          <textarea
            className="log-textarea"
            rows={8}
            placeholder="Paste HDFS log lines here (e.g., 081109 203615 148 INFO dfs.DataNode$DataXceiver: Receiving block blk_...)"
            value={pasteText}
            onChange={(e) => setPasteText(e.target.value)}
          />
          <div className="action-row">
            {pasteText && (
              <button
                type="button"
                className="btn btn-ghost"
                onClick={() => setPasteText("")}
                disabled={loading}
              >
                <Trash2 size={15} />
                Clear
              </button>
            )}
            <button
              type="button"
              className="btn btn-primary"
              onClick={handleAnalyzePaste}
              disabled={loading || !pasteText.trim()}
            >
              <Play size={15} />
              {loading ? "Scoring blocks..." : "Analyze Pasted Lines"}
            </button>
          </div>
        </div>
      )}

      {displayError && (
        <div className="alert-error" role="alert">
          <AlertCircle size={16} />
          <span>{displayError}</span>
        </div>
      )}
    </section>
  );
}

