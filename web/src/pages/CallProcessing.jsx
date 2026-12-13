import { useEffect, useState } from "react";
import { useParams, Link, useNavigate } from "react-router-dom";

const API_BASE = import.meta.env.VITE_API_URL || "http://127.0.0.1:8080";

export default function CallProcessing() {
  const { id } = useParams();
  const [call, setCall] = useState(null);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [error, setError] = useState("");
  const [statusMessage, setStatusMessage] = useState("");
  const [showSummary, setShowSummary] = useState(false);
  const [apiKey, setApiKey] = useState("");
  const [apiKeySet, setApiKeySet] = useState(false);
  const [showKey, setShowKey] = useState(false);

  async function fetchCall() {
    setError("");
    setStatusMessage("");
    try {
      const token = localStorage.getItem("token");
      const res = await fetch(`${API_BASE}/api/calls/${id}`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) {
        const text = await res.text();
        if (res.status === 404) {
          // Show nothing on home page with no recording
          setCall({ id, status: "none", audio_path: null, summary: null, transcript: null });
          setShowSummary(false);
          return;
        }
        throw new Error(`Failed to load recording (${res.status})`);
      }
      const data = await res.json();
      setCall(data);
      // If recording has a summary, show it
      if (data.summary) {
        setShowSummary(true);
      }
    } catch (err) {
      setError(err.message || "Could not fetch recording details.");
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

    // Check file type
    const allowedTypes = ["audio/mpeg", "audio/wav", "audio/m4a", "audio/ogg", "audio/webm", "audio/x-m4a"];
    if (!allowedTypes.includes(file.type) && !file.name.match(/\.(mp3|wav|m4a|ogg|webm)$/i)) {
      setError("Invalid file type. Please upload mp3, wav, m4a, ogg, or webm.");
      return;
    }

    // Check file size (max 100MB)
    if (file.size > 100 * 1024 * 1024) {
      setError("File is too large. Maximum size is 100MB.");
      return;
    }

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
        const errData = await res.json();
        throw new Error(errData.detail || `Upload failed (${res.status})`);
      }
      const data = await res.json();
      setCall(data);
      setStatusMessage(
        `Recording uploaded - ${data.file_name} (${Math.round(data.file_size / 1024)} KB) - Recording ID: ${data.id}. Click "Process now" to generate the summary.`
      );
      setUploading(false);
    } catch (err) {
      setError(err.message || "Upload failed.");
      setUploading(false);
      e.target.value = "";
    }
  }

  async function handleProcessNow() {
    setProcessing(true);
    setError("");
    setStatusMessage("Starting processing...");

    try {
      const token = localStorage.getItem("token");
      const res = await fetch(`${API_BASE}/api/calls/${id}/process`, {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) {
        const errData = await res.json();
        throw new Error(errData.detail || `Processing failed (${res.status})`);
      }

      // Poll for processing to complete
      for (let attempt = 0; attempt < 60; attempt += 1) {
        await new Promise((resolve) => setTimeout(resolve, 3000));
        const refreshRes = await fetch(`${API_BASE}/api/calls/${id}`, {
          headers: token ? { Authorization: `Bearer ${token}` } : {},
        });
        if (refreshRes.ok) {
          const updated = await refreshRes.json();
          setCall(updated);
          if (updated.summary) {
            setShowSummary(true);
            setProcessing(false);
            setStatusMessage("Summary generated.");
            break;
          }
          if (updated.status === "failed") {
            setError(updated.error || "Processing failed.");
            setProcessing(false);
            break;
          }
          // Update status message based on what we can see
          if (updated.status === "uploaded") {
            setStatusMessage("Recording uploaded, transcribing...");
          } else if (updated.status === "processing") {
            setStatusMessage("Processing recording...");
          }
        }
      }
      if (!call.summary) {
        setError("Processing timed out.");
        setProcessing(false);
      }
    } catch (err) {
      setError(err.message || "Processing failed.");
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
        const errData = await res.json();
        throw new Error(errData.detail || `Regenerate failed (${res.status})`);
      }

      // Poll for the updated recording data
      for (let attempt = 0; attempt < 20; attempt += 1) {
        await new Promise((resolve) => setTimeout(resolve, 2000));
        const refreshRes = await fetch(`${API_BASE}/api/calls/${id}`, {
          headers: token ? { Authorization: `Bearer ${token}` } : {},
        });
        if (refreshRes.ok) {
          const updated = await refreshRes.json();
          setCall(updated);
          if (updated.summary) {
            setStatusMessage("Summary regenerated.");
            break;
          }
        }
      }
    } catch (err) {
      setError(err.message || "Regenerate failed.");
    } finally {
      setProcessing(false);
    }
  }

  // New recording button - reset the page
  async function handleNewRecording() {
    setError("");
    setStatusMessage("");
    setShowSummary(false);
    await fetchCall();
  }

  // Helper: copy to clipboard
  async function copySummary() {
    if (navigator.clipboard) {
      await navigator.clipboard.writeText(call?.summary || "");
    } else {
      // Fallback for older browsers
      const textarea = document.createElement("textarea");
      textarea.value = call?.summary || "";
      document.body.appendChild(textarea);
      textarea.select();
      document.execCommand("copy");
      document.body.removeChild(textarea);
    }
  }

  // Helper: download as text file
  function downloadSummaryText() {
    if (!call?.summary) return;
    const element = document.createElement("a");
    const blob = new Blob([call.summary], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    element.href = url;
    element.download = `recording-${call.id}-summary.txt`;
    element.click();
    URL.revokeObjectURL(url);
  }

  // API key management functions
  async function saveApiKey() {
    setError("");
    try {
      const res = await fetch(`${API_BASE}/api/key`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ key: apiKey }),
      });
      if (!res.ok) {
        const errData = await res.json();
        setError(errData.detail || "Failed to save key");
        return;
      }
      const data = await res.json();
      setApiKeySet(true);
      setApiKey(data.masked || "");
      setStatusMessage("API key saved and validated.");
    } catch (err) {
      setError(err.message || "Failed to save key");
    }
  }

  async function removeApiKey() {
    if (processing) {
      if (confirm("A recording is processing. Removing the key will stop it. Remove anyway?")) {
        // Confirm to stop
        await fetch(`${API_BASE}/api/key/delete`, { method: "POST" });
        setApiKeySet(false);
        setApiKey("");
        setProcessing(false);
        setStatusMessage("Key removed. Processing stopped.");
        // Refresh the call data
        await fetchCall();
      }
      return;
    }
    
    await fetch(`${API_BASE}/api/key/delete`, { method: "POST" });
    setApiKeySet(false);
    setApiKey("");
    setStatusMessage("Key removed.");
    // Refresh the call data
    await fetchCall();
  }

  async function toggleKeyVisibility() {
    setShowKey(!showKey);
  }

  // If no recording or loading, show placeholder
  if (loading) {
    return <div className="p-6 text-sm text-slate-600">Loading recording details...</div>;
  }

  // If no recording found (404) - show nothing on home page
  if (!call && !error) {
    return null;
  }

  // If error state shown
  if (!call && error) {
    return (
      <div className="space-y-3 p-6">
        <p className="text-sm text-red-600">{error}</p>
      </div>
    );
  }

  // If no summary yet, show upload/process interface
  if (!call?.summary) {
    return (
      <div className="mx-auto max-w-2xl space-y-8 p-6">
        {/* Gemini API Key Card - at the top, above Step 1 */}
        <div className="rounded-2xl bg-slate-900 p-5 mb-6 border border-slate-700">
          <h3 className="mb-3 text-sm font-medium text-indigo-400 uppercase tracking-wide">Gemini API key</h3>
          
          {/* Status line */}
          {apiKeySet ? (
            <div className="mb-3 p-3 rounded-md bg-green-500/10 text-green-400 text-sm">
              <div>Key active: {call?.summary ? apiKey : "AIza...XXXX"}</div>
              <small className="block mt-1">Last 4 characters shown for security</small>
            </div>
          ) : (
            <div className="mb-3 p-3 rounded-md bg-slate-800 text-slate-500 text-sm">
              <strong>No key set</strong><br/>
              <small>Enter your Gemini API key to enable processing</small>
            </div>
          )}
          
          {/* Input and buttons */}
          <div className="flex flex-col sm:flex-row gap-2">
            <div className="flex-1 rounded-md bg-slate-800 px-3 py-2.5 text-sm focus:outline-none focus:ring-indigo-500">
              <input
                type={showKey ? "text" : "password"}
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder="Enter GEMINI_API_KEY"
                onFocus={() => setShowKey(true)}
                onBlur={() => setShowKey(false)}
                className="w-full bg-transparent text-white outline-none"
              />
            </div>
            <button
              onClick={saveApiKey}
              className="rounded-md bg-indigo-600 px-3 py-2 text-sm font-medium text-white hover:bg-indigo-700"
              disabled={apiKeySet || !apiKey}
            >
              Save key
            </button>
            {apiKeySet ? (
              <button
                onClick={removeApiKey}
                className="rounded-md bg-red-600 px-3 py-2 text-sm font-medium text-white hover:bg-red-700"
              >
                Remove key
              </button>
            ) : null}
          </div>
          
          {/* Notes */}
          <div className="mt-3 text-xs text-slate-400">
            <div>Your key is kept in the server's memory only and is removed when you press Remove key, log out, or after 60 minutes idle.</div>
            <div className="mt-1">Removing the key here does not delete it at Google. Delete it in Google AI Studio if you want it disabled.</div>
            <div className="mt-1 text-indigo-400 cursor-pointer underline">Use a paid-tier key for private recordings; free-tier content may be used by Google to improve products.</div>
          </div>
        </div>

        {/* Step labels */}
        <div className="flex text-sm text-slate-500 mb-6">
          <div className="flex-1 border-b-2 border-indigo-600 pb-1 px-1 relative z-10 transition-colors">Step 1: Choose file</div>
          <div className="flex-1 border-b-2 border-indigo-600 pb-1 px-1 relative z-10 transition-colors">Step 2: Upload</div>
          <div className="flex-1 border-b-2 border-indigo-600 pb-1 px-1 relative z-10 transition-colors">Step 3: Process</div>
        </div>

        <h1 className="mt-1 text-2xl font-bold text-slate-900">Audio Summary</h1>
        <p className="mt-2 text-slate-500 text-sm">Upload a recording and get a full detailed summary</p>

        {/* Status message - only errors in red */}
        {error && (
          <div className="rounded-md bg-red-50 px-4 py-2.5 text-sm text-red-700 mb-4">
            {error}
          </div>
        )}

        {/* Upload section - button styled, disabled when uploading */}
        <div>
          <label className="cursor-pointer">
            <input
              type="file"
              accept="audio/mp3, audio/wav, audio/m4a, audio/ogg, audio/webm"
              onChange={handleUpload}
              disabled={uploading || !apiKeySet}
            />
            {uploading ? (
              <span className="text-sm text-slate-500">Uploading...</span>
            ) : (
              <span>Upload recording</span>
            )}</label>
          {uploading && <p className="text-xs text-slate-500 mt-2">Select an audio file</p>}
        </div>

        {/* After successful upload - show file info */}
        {call?.audio_path && !call?.summary && (
          <div className="rounded-md bg-indigo-50 px-4 py-3 mb-6 text-sm text-slate-800">
            <div className="font-medium">File:</div>
            <div>{call.file_name ?? "unknown"}</div>
            <div className="text-right">
              <div>Size: {Math.round(call.file_size / 1024)} KB</div>
              <div>Recording ID: {call.id}</div>
            </div>
          </div>
        )}

        {/* Process button - disabled until recording uploaded */}
        <div>
          <button
            onClick={handleProcessNow}
            disabled={processing || !call?.audio_path || !apiKeySet}
            className="rounded-md bg-indigo-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-indigo-700 w-full"
          >
            {processing ? "Processing..." : "Process now"}
          </button>
        </div>
      </div>
    );
  }

  // Done state - show summary and transcript
  return (
    <div className="mx-auto max-w-2xl space-y-6 p-6">
      {/* Summary card first */}
      <div className="rounded-2xl bg-white border border-slate-200 p-6 shadow-sm mb-8">
        <h3 className="mb-4 text-sm font-medium text-slate-700 uppercase tracking-wide">
          Summary
        </h3>
        <div className="text-sm text-slate-800 leading-relaxed">
          {call.summary}
        </div>
      </div>

      {/* Action buttons */}
      <div className="mb-6 flex gap-3">
        <button
          onClick={copySummary}
          className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700">
          Copy summary
        </button>
        <button
          onClick={downloadSummaryText}
          className="rounded-md bg-green-600 px-4 py-2 text-sm font-medium text-white hover:bg-green-700">
          Download text
        </button>
        {call?.part_info && (
          <button
            onClick={handleRegenerateSummary}
            className="rounded-md bg-yellow-600 px-4 py-2 text-sm font-medium text-white hover:bg-yellow-800">
            Regenerate summary
          </button>
        )}
        <button
          onClick={handleNewRecording}
          className="rounded-md bg-gray-300 px-4 py-2 text-sm font-medium text-white hover:bg-gray-400">
          New recording
        </button>
      </div>

      {/* Collapsed "Full Transcript" section at the bottom */}
      {call?.transcript && (
        <details className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
          <summary className="cursor-pointer text-sm font-medium text-slate-600 underline">
            Full Transcript ({call.transcript.length > 200 ? call.transcript.substring(0, 200) + "..." : call.transcript.length} chars)
          </summary>
          <p className="mt-2 text-xs text-slate-500">{call.transcript}</p>
          <button
            onClick={downloadSummaryText}
            className="mt-2 rounded-md bg-purple-600 px-4 py-2 text-xs font-medium text-white hover:bg-purple-700">
            Download transcript
          </button>
        </details>
      )}
    </div>
  );
}