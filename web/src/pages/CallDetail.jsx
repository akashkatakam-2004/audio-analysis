import { useEffect, useState } from "react";
import { useParams, Link } from "react-router-dom";

const API_BASE = import.meta.env.VITE_API_URL || "http://127.0.0.1:8080";

export default function CallDetail() {
  const { id } = useParams();
  const [call, setCall] = useState(null);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [error, setError] = useState("");
  const [statusMessage, setStatusMessage] = useState("");

  async function fetchCall() {
    setError("");
    try {
      const token = localStorage.getItem("token");
      const res = await fetch(`${API_BASE}/api/calls/${id}`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) {
        throw new Error(`Failed to load call (${res.status})`);
      }
      const data = await res.json();
      setCall(data);
    } catch (err) {
      setError(err.message || "Could not fetch call details.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    fetchCall();
  }, [id]);

  async function handleUpload(e) {
    const file = e.target.files?.[0];
    if (!file) return;

    setUploading(true);
    setError("");
    setStatusMessage("");

    try {
      const formData = new FormData();
      formData.append("file", file);

      const token = localStorage.getItem("token");
      const res = await fetch(`${API_BASE}/api/calls/${id}/audio`, {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        body: formData,
      });
      if (!res.ok) {
        throw new Error(`Upload failed (${res.status})`);
      }
      setStatusMessage("Recording uploaded. Click \"Process now\" to generate the detailed summary.");
      await fetchCall();
    } catch (err) {
      setError(err.message || "Upload failed.");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  }

  async function handleProcessNow() {
    setProcessing(true);
    setError("");
    setStatusMessage("Processing recording and generating detailed summary (part-by-part)...");

    try {
      const token = localStorage.getItem("token");
      const res = await fetch(`${API_BASE}/api/calls/${id}/process`, {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) {
        throw new Error(`Processing failed (${res.status})`);
      }

      // Poll while processing
      for (let attempt = 0; attempt < 40; attempt += 1) {
        await new Promise((resolve) => setTimeout(resolve, 2000));
        const refreshRes = await fetch(`${API_BASE}/api/calls/${id}`, {
          headers: token ? { Authorization: `Bearer ${token}` } : {},
        });
        if (refreshRes.ok) {
          const updated = await refreshRes.json();
          setCall(updated);
          if (updated.summary) {
            break;
          }
        }
      }
      setStatusMessage("Summary generated.");
    } catch (err) {
      setError(err.message || "Processing failed.");
    } finally {
      setProcessing(false);
    }
  }

  // Regenerate summary from saved transcript
  async function handleRegenerateSummary() {
    setProcessing(true);
    setError("");
    setStatusMessage("Regenerating summary from saved transcript...");

    try {
      const token = localStorage.getItem("token");
      const res = await fetch(`${API_BASE}/api/calls/${id}/regenerate`, {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) {
        throw new Error(`Regenerate failed (${res.status})`);
      }

      // Poll for the updated call data
      for (let attempt = 0; attempt < 20; attempt += 1) {
        await new Promise((resolve) => setTimeout(resolve, 2000));
        const refreshRes = await fetch(`${API_BASE}/api/calls/${id}`, {
          headers: token ? { Authorization: `Bearer ${token}` } : {},
        });
        if (refreshRes.ok) {
          const updated = await refreshRes.json();
          setCall(updated);
          if (updated.summary) {
            break;
          }
        }
      }
      setStatusMessage("Summary regenerated.");
    } catch (err) {
      setError(err.message || "Regenerate failed.");
    } finally {
      setProcessing(false);
    }
  }

  if (loading) {
    return <div className="p-6 text-sm text-slate-600">Loading call details...</div>;
  }

  if (error && !call) {
    return (
      <div className="space-y-3 p-6">
        <p className="text-sm text-red-600">{error}</p>
        <Link to="/" className="text-sm font-medium text-blue-600 underline">
          Back to calls
        </Link>
      </div>
    );
  }

  // If no summary yet, show call instructions
  if (!call?.summary) {
    return (
      <div className="mx-auto max-w-5xl space-y-8 p-8">
        <Link to="/" className="text-xs font-medium text-blue-600 hover:underline">
          Back to calls
        </Link>
        <h1 className="mt-1 text-xl font-bold text-slate-900">Call #{call?.id ?? id}</h1>
        <p className="text-xs text-slate-500">
          Status: {call?.status || "ready"}
        </p>
        <p className="text-base text-slate-600 mb-6">
          Upload a recording and press "Process now" to generate the full detailed summary.
        </p>
      </div>
    );
  }

  const summary = call.summary;
  const transcript = call?.transcript_segments || call?.analysis || call?.transcript || null;
  const tokens_used = call.tokens_used || null;
  const estimated_cost = call.estimated_cost || null;
  const part_info = call.part_info || null;

  // Helper: copy to clipboard
  async function copySummary() {
    if (navigator.clipboard) {
      await navigator.clipboard.writeText(summary);
    } else {
      // Fallback for older browsers
      const textarea = document.createElement("textarea");
      textarea.value = summary;
      document.body.appendChild(textarea);
      textarea.select();
      document.execCommand("copy");
      document.body.removeChild(textarea);
    }
  }

  // Helper: download as text file
  function downloadSummaryText() {
    const element = document.createElement("a");
    const blob = new Blob([summary], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    element.href = url;
    element.download = `call-${call.id}-summary.txt`;
    element.click();
    URL.revokeObjectURL(url);
  }

  // Helper: download transcript as text file
  function downloadTranscriptText() {
    if (!transcript) return;
    const element = document.createElement("a");
    const blob = new Blob([transcript], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    element.href = url;
    element.download = `call-${call.id}-transcript.txt`;
    element.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="mx-auto max-w-5xl space-y-8 p-8">
      <Link to="/" className="text-xs font-medium text-blue-600 hover:underline">
        Back to calls
      </Link>
      <h1 className="mt-1 text-xl font-bold text-slate-900">Call #{call?.id ?? id}</h1>
      <p className="text-xs text-slate-500">
        Status: {call?.status || "ready"}
      </p>

      {/* Progress/status message while processing */}
      {statusMessage && (
        <div className="rounded-md bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800">
          {statusMessage}
        </div>
      )}

      {/* Error state */}
      {error && (
        <div className="rounded-md bg-red-50 px-4 py-2.5 text-sm text-red-700">
          {error}
        </div>
      )}

      {/* Token/Cost info */}
      {tokens_used !== null || estimated_cost !== null && (
        <div className="rounded-md bg-gray-50 px-4 py-2.5 text-sm text-slate-700 mb-4">
          {tokens_used !== null && (
            <div className="text-xs text-slate-600 mb-1">
              Tokens used: {tokens_used}
            </div>
          )}
          {estimated_cost !== null && (
            <div className="text-xs text-slate-600 mb-1">
              Estimated cost: ${estimated_cost.toFixed(4)}
            </div>
          )}
        </div>
      )}

      {/* ONE BIG CARD: Detailed Summary FIRST */}
      <div className="rounded-2xl bg-white border border-slate-200 p-6 shadow-sm mb-8">
        <h3 className="mb-4 text-sm font-medium text-slate-700 uppercase tracking-wide">
          Detailed Summary
        </h3>
        <div className="text-sm text-slate-800 leading-relaxed">
          {summary}
        </div>
      </div>

      {/* Action buttons */}
      <div className="mb-6 flex gap-3">
        <button
          onClick={copySummary}
          className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
        >
          Copy summary
        </button>
        <button
          onClick={downloadSummaryText}
          className="rounded-md bg-green-600 px-4 py-2 text-sm font-medium text-white hover:bg-green-700"
        >
          Download text
        </button>
        {part_info && (
          <button
            onClick={handleRegenerateSummary}
            className="rounded-md bg-yellow-600 px-4 py-2 text-sm font-medium text-white hover:bg-yellow-800"
          >
            Regenerate summary
          </button>
        )}
      </div>

      {/* Full Transcript in collapsed section at the bottom */}
      {transcript && (
        <details className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
          <summary className="cursor-pointer text-sm font-medium text-slate-600 underline">
            Full Transcript ({transcript.length > 200 ? transcript.substring(0, 200) + "..." : transcript.length} chars)
          </summary>
          <p className="mt-2 text-xs text-slate-500">
            {transcript}
          </p>
          {downloadTranscriptText ? (
            <button
              onClick={downloadTranscriptText}
              className="mt-2 rounded-md bg-purple-600 px-4 py-2 text-xs font-medium text-white hover:bg-purple-700"
            >
              Download transcript
            </button>
          ) : null}
        </details>
      )}
    </div>
  );
}