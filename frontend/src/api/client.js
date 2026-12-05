const rawBase = import.meta.env.VITE_API_URL || "/api";
const API_BASE = rawBase.replace(/\/+$/, "");

async function handleResponse(res) {
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body && body.detail) {
        message = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
      }
    } catch {
      // Ignore JSON parse failure on non-JSON error responses
    }
    throw new Error(message);
  }
  return res.json();
}

export async function fetchHealth() {
  const res = await fetch(`${API_BASE}/health`);
  return handleResponse(res);
}

export async function fetchMetrics() {
  const res = await fetch(`${API_BASE}/metrics`);
  return handleResponse(res);
}

export async function predictFile(file) {
  const formData = new FormData();
  formData.append("file", file);
  const res = await fetch(`${API_BASE}/predict`, {
    method: "POST",
    body: formData,
  });
  return handleResponse(res);
}

export async function predictLines(lines) {
  const res = await fetch(`${API_BASE}/predict/lines`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ lines }),
  });
  return handleResponse(res);
}

