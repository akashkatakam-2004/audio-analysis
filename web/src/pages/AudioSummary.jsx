import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

const hostedApi = import.meta.env.VITE_HOSTED_API_URL?.replace(/\/$/, "");
const BASE = `${hostedApi || ""}/api/audio-summary`;
const activeJob = (status) => ["transcribing", "summarizing", "translating"].includes(status);
const results = [["Overview", "overview"], ["Detailed notes", "notes"], ["All facts", "facts"]];
const teluguResults = [["సారాంశం", "overview"], ["వివరణాత్మక గమనికలు", "notes"], ["అన్ని వాస్తవాలు", "facts"]];

async function request(path, options) {
  const headers = new Headers(options?.headers);
  if (hostedApi) {
    const storageKey = "audio-summary-browser-session";
    let session = localStorage.getItem(storageKey);
    if (!session) {
      session = crypto.randomUUID().replaceAll("-", "");
      localStorage.setItem(storageKey, session);
    }
    headers.set("X-Audio-Session", session);
  }
  const response = await fetch(`${BASE}${path}`, { ...options, headers });
  if (response.status === 204) return;
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const error = new Error(typeof body?.detail === "string" ? body.detail : `Request failed (${response.status}).`);
    error.status = response.status;
    throw error;
  }
  return body;
}

const primary = "rounded-lg bg-emerald-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-900 disabled:cursor-not-allowed disabled:opacity-40";
const secondary = "rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-800 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40";

export default function AudioSummary() {
  const { recordingId } = useParams();
  const navigate = useNavigate();
  const [key, setKey] = useState("");
  const [showKey, setShowKey] = useState(false);
  const [keyStatus, setKeyStatus] = useState({ active: false });
  const [keyBusy, setKeyBusy] = useState(false);
  const [keyError, setKeyError] = useState("");
  const [file, setFile] = useState(null);
  const [preparedTranscript, setPreparedTranscript] = useState(null);
  const [record, setRecord] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [browserProgress, setBrowserProgress] = useState("");
  const [teluguFor, setTeluguFor] = useState(null);
  const current = record?.id === recordingId ? record : null;
  const processing = activeJob(current?.status);
  const isTelugu = Boolean(current?.telugu_summary && teluguFor === recordingId);
  const shownSummary = isTelugu ? current.telugu_summary : current?.summary;
  const shownSections = isTelugu ? teluguResults : results;
  const recordPath = `/recordings/${recordingId}`;

  useEffect(() => {
    request("/key").then(setKeyStatus).catch((err) => setKeyError(err.message));
  }, []);

  useEffect(() => {
    setError("");
    setNotice("");
    if (!recordingId) return;
    let cancelled = false;
    request(recordPath).then((data) => {
      if (!cancelled) setRecord(data);
    }).catch((err) => {
      if (!cancelled) setError(err.message);
    });
    return () => { cancelled = true; };
  }, [recordingId, recordPath]);

  useEffect(() => {
    if (!processing) return;
    let cancelled = false;
    let timer;
    async function refresh() {
      try {
        const data = await request(recordPath);
        if (cancelled) return;
        setRecord(data);
        if (!activeJob(data.status)) return;
      } catch (err) {
        if (cancelled) return;
        if (err.status === 404) {
          setError(err.message);
          setRecord(null);
          return;
        }
      }
      timer = setTimeout(refresh, 2000);
    }
    timer = setTimeout(refresh, 1500);
    return () => { cancelled = true; clearTimeout(timer); };
  }, [processing, recordPath]);

  async function saveKey(event) {
    event.preventDefault();
    setKeyBusy(true);
    setKeyError("");
    try {
      const status = await request("/key", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ key: key.trim() }),
      });
      setKeyStatus(status);
      setKey("");
      setShowKey(false);
    } catch (err) {
      setKeyError(err.message);
    } finally {
      setKeyBusy(false);
    }
  }

  async function removeKey() {
    if (processing && !window.confirm("Remove the key? The current job can finish with the key it already has.")) return;
    setKeyBusy(true);
    setKeyError("");
    try {
      await request("/key", { method: "DELETE" });
      setKeyStatus({ active: false });
    } catch (err) {
      setKeyError(err.message);
    } finally {
      setKeyBusy(false);
    }
  }

  async function changeRecording(path, options) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      return await request(path, options);
    } catch (err) {
      setError(err.message);
      if (err.status === 401) setKeyStatus({ active: false });
      throw err;
    } finally {
      setBusy(false);
    }
  }

  async function upload(event) {
    event.preventDefault();
    if (!file) return;
    if (file.size > 1024 ** 3) {
      setError("Choose a file up to 1 GB.");
      return;
    }
    try {
      let uploaded;
      if (hostedApi) {
        setBusy(true);
        setError("");
        let transcript = preparedTranscript;
        if (!transcript) {
          setBrowserProgress("Preparing audio and the browser speech model…");
          const { transcribeInBrowser } = await import("../browserTranscription");
          transcript = await transcribeInBrowser(file, setBrowserProgress);
          setPreparedTranscript(transcript);
        }
        setBrowserProgress("Saving the transcript…");
        uploaded = await changeRecording("/transcripts", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(transcript),
        });
      } else {
        const data = new FormData();
        data.append("file", file);
        uploaded = await changeRecording("/recordings", { method: "POST", body: data });
      }
      setRecord(uploaded);
      setFile(null);
      setPreparedTranscript(null);
      navigate(`/recordings/${uploaded.id}`);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
      setBrowserProgress("");
    }
  }

  async function toggleTelugu() {
    setNotice("");
    if (isTelugu) {
      setTeluguFor(null);
      return;
    }
    if (current.telugu_summary) {
      setTeluguFor(recordingId);
      return;
    }
    try {
      const translated = await changeRecording(`${recordPath}/translate/telugu`, { method: "POST" });
      setRecord(translated);
      setTeluguFor(recordingId);
    } catch {
      // The request handler displays the error.
    }
  }

  async function process() {
    setTeluguFor(null);
    try {
      setRecord(await changeRecording(`${recordPath}/process`, { method: "POST" }));
    } catch {
      // The request handler displays the error.
    }
  }

  async function deleteRecording() {
    if (!window.confirm("Permanently delete this recording, transcript, and summary?")) return;
    try {
      await changeRecording(recordPath, { method: "DELETE" });
      setRecord(null);
      navigate("/", { replace: true });
    } catch {
      // The request handler displays the error.
    }
  }

  function summaryText() {
    return shownSections.map(([label, property]) => `${label}\n${shownSummary[property]}`).join("\n\n");
  }

  async function copySummary() {
    try {
      await navigator.clipboard.writeText(summaryText());
      setNotice("Summary copied.");
    } catch {
      setNotice("Could not copy the summary. You can download it instead.");
    }
  }

  function downloadSummary() {
    const url = URL.createObjectURL(new Blob([summaryText()], { type: "text/plain;charset=utf-8" }));
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `${current.name.replace(/\.[^.]+$/, "")}-summary${isTelugu ? "-te" : ""}.txt`;
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return (
    <main className="min-h-screen bg-[#f6f7f4] px-4 py-10 text-slate-900 sm:px-8 sm:py-14">
      <div className="mx-auto max-w-3xl space-y-5">
        <header className="mb-8 border-b border-slate-200 pb-6">
          <h1 className="text-4xl font-bold tracking-tight sm:text-5xl">Audio Summary</h1>
          <p className="mt-3 text-sm text-slate-600">Turn a recording into a transcript, timestamped notes, and a summary.</p>
        </header>

        <section aria-labelledby="nvidia-key" className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 id="nvidia-key" className="text-lg font-semibold">NVIDIA API key</h2>
            {keyStatus.active && <span className="text-sm font-medium text-emerald-800" role="status">Active {keyStatus.masked}</span>}
          </div>
          <p className="mt-1 text-sm text-slate-600">Nemotron 3.5 Lightning summarizes the transcript.</p>
          {keyStatus.active ? (
            <button type="button" onClick={removeKey} disabled={keyBusy} className={`${secondary} mt-4`}>Remove key</button>
          ) : (
            <form onSubmit={saveKey} className="mt-4 flex flex-wrap items-center gap-2">
              <input aria-label="NVIDIA API key" type={showKey ? "text" : "password"} value={key}
                onChange={(event) => setKey(event.target.value)} placeholder="Paste your NVIDIA API key"
                autoComplete="off" spellCheck={false} disabled={keyBusy} className="input min-w-52 flex-1" />
              <button className={secondary} type="button" onClick={() => setShowKey(!showKey)}>{showKey ? "Hide" : "Show"}</button>
              <button className={primary} disabled={keyBusy || !key.trim()}>{keyBusy ? "Testing…" : "Save & test"}</button>
            </form>
          )}
          {keyError && <p role="alert" className="mt-3 text-sm text-red-700">{keyError}</p>}
          <p className="mt-3 text-xs text-slate-600">The key is held in memory and expires after 60 minutes of inactivity. Use non-confidential recordings for NVIDIA’s free endpoint.</p>
        </section>

        <section aria-labelledby="recording" className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-6">
          <h2 id="recording" className="text-lg font-semibold">{current ? "Recording" : hostedApi ? "Choose a recording" : "Upload a recording"}</h2>
          {!recordingId ? (
            <form onSubmit={upload} className="mt-4 space-y-4">
              <input aria-label="Audio file" type="file" accept=".mp3,.wav,.m4a,.ogg,.webm" disabled={busy}
                onChange={(event) => { setFile(event.target.files[0] || null); setPreparedTranscript(null); setError(""); }}
                className="block w-full text-sm text-slate-700 file:mr-3 file:rounded-md file:border-0 file:bg-slate-100 file:px-3 file:py-2 file:font-semibold file:text-slate-800" />
              <p className="text-xs text-slate-600">MP3, WAV, M4A, OGG, or WEBM · Up to 1 GB</p>
              {hostedApi && <p className="text-sm text-slate-600">Audio stays on your device. Keep this tab open while the browser transcribes it.</p>}
              <button className={primary} disabled={!file || !keyStatus.active || busy}>
                {busy ? "Working…" : hostedApi ? (preparedTranscript ? "Save transcript" : "Transcribe recording") : "Upload"}
              </button>
              {browserProgress && <p role="status" className="text-sm text-emerald-800">{browserProgress}</p>}
            </form>
          ) : current ? (
            <>
              <p className="mt-2 break-all text-sm text-slate-700">{current.name} · {(current.size / 1024 ** 2).toFixed(1)} MB</p>
              {processing && <p role="status" className="mt-4 rounded-lg bg-emerald-50 p-3 text-sm text-emerald-950">
                {current.status === "transcribing"
                  ? Number.isInteger(current.transcription_progress)
                    ? `Transcribing audio on this PC… ${current.transcription_progress}%`
                    : "Preparing the speech model and audio…"
                  : current.status === "translating"
                    ? "Translating report to Telugu…"
                    : "Generating summary with NVIDIA…"}
              </p>}
              <div className="mt-4 flex flex-wrap gap-2">
                {(!current.summary || current.status === "failed") && !processing && (
                  <button type="button" className={primary} onClick={process} disabled={!keyStatus.active || busy}>
                    {current.status === "failed" ? "Retry processing" : hostedApi ? "Generate report" : "Process recording"}
                  </button>
                )}
                {!processing && <Link to="/" className={secondary} onClick={() => setFile(null)}>New recording</Link>}
                {!processing && <button type="button" onClick={deleteRecording} disabled={busy} className={`${secondary} text-red-800`}>Delete recording</button>}
              </div>
            </>
          ) : !error && <p role="status" className="mt-2 text-sm text-slate-600">Loading recording…</p>}
          {(error || current?.error) && <p role="alert" className="mt-4 text-sm text-red-700">{error || current.error}</p>}
          {!current && recordingId && error && <Link to="/" className="mt-3 inline-block text-sm font-medium text-emerald-800 underline">Back to upload</Link>}
        </section>

        {shownSummary && (
          <section aria-label="Summary" className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-6">
            <div className="flex flex-wrap gap-2">
              <button type="button" className={secondary} onClick={toggleTelugu}
                aria-label={isTelugu ? "Show original report" : "Show report in Telugu"}
                disabled={!current.telugu_summary && (!keyStatus.active || busy || processing)}>
                {isTelugu ? "Original" : <span lang="te">తెలుగు</span>}
              </button>
              <button type="button" className={secondary} onClick={copySummary}>Copy summary</button>
              <button type="button" className={secondary} onClick={downloadSummary}>Download summary</button>
              <button type="button" className={secondary} onClick={process} disabled={!keyStatus.active || busy || processing}>Regenerate</button>
            </div>
            {notice && <p role="status" className="mt-3 text-sm text-slate-600">{notice}</p>}
            {shownSections.map(([title, property]) => (
              <section className="mt-6 border-t border-slate-200 pt-5" key={property} lang={isTelugu ? "te" : undefined}>
                <h2 className="text-lg font-semibold">{title}</h2>
                <p className="mt-2 whitespace-pre-wrap break-words text-sm leading-relaxed text-slate-700">{shownSummary[property]}</p>
              </section>
            ))}
          </section>
        )}
        {current?.transcript && (
          <details className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-6">
            <summary className="cursor-pointer text-lg font-semibold">Full transcript</summary>
            <p className="mt-3 whitespace-pre-wrap break-words text-sm leading-relaxed text-slate-700">{current.transcript}</p>
          </details>
        )}
      </div>
    </main>
  );
}
