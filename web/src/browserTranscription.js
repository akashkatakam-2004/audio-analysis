import { ALL_FORMATS, AudioBufferSink, BlobSource, Input } from "mediabunny";

const sampleRate = 16000;
const samplesPerWindow = 30 * sampleRate;

function recognize(worker, samples, progress, onStatus) {
  return new Promise((resolve, reject) => {
    worker.onmessage = ({ data }) => {
      if (data.type === "loading") {
        onStatus(`Downloading the speech model… ${data.progress}% of current file`);
      } else if (data.type === "initializing") {
        onStatus("Initializing the browser speech model…");
      } else if (data.type === "recognizing") {
        onStatus(`Transcribing in your browser… ${progress}%`);
      } else if (data.type === "result") {
        resolve(data.segments);
      } else {
        reject(new Error(`Browser transcription failed. ${data.message}`));
      }
    };
    worker.onerror = () => reject(new Error("The browser could not start the speech model. Try a current desktop browser."));
    worker.postMessage({ samples }, [samples.buffer]);
  });
}

export async function transcribeInBrowser(file, onStatus) {
  const input = new Input({ source: new BlobSource(file), formats: ALL_FORMATS });
  let worker;
  try {
    const track = await input.getPrimaryAudioTrack();
    if (!track || !(await track.canDecode())) {
      throw new Error("This browser cannot decode this audio format. Try an MP3 or WAV file in a current desktop browser.");
    }
    const firstTime = await track.getFirstTimestamp();
    const duration = (await track.computeDuration()) - firstTime;
    if (!Number.isFinite(duration) || duration <= 0) throw new Error("Could not read the audio duration.");

    worker = new Worker(new URL("./speech.worker.js", import.meta.url), { type: "module" });
    const segments = [];
    const totalSamples = Math.ceil(duration * sampleRate);
    let windowStart = 0;
    let window = new Float32Array(samplesPerWindow);
    let hasAudio = false;

    async function finishWindow() {
      const progress = Math.floor(100 * Math.min(windowStart, totalSamples) / totalSamples);
      onStatus(`Transcribing in your browser… ${progress}%`);
      if (hasAudio) {
        const sampleCount = Math.min(samplesPerWindow, totalSamples - windowStart);
        const samples = window.subarray(0, sampleCount);
        const result = await recognize(worker, samples, progress, onStatus);
        for (const item of result) {
          const text = item.text?.trim();
          const relativeStart = Math.max(0, Number(item.timestamp?.[0]) || 0);
          const start = windowStart / sampleRate + relativeStart;
          if (text && relativeStart * sampleRate < sampleCount && start < duration) {
            segments.push({ start, text });
          }
        }
      }
      windowStart += samplesPerWindow;
      window = new Float32Array(samplesPerWindow);
      hasAudio = false;
    }

    for await (const { buffer, timestamp } of new AudioBufferSink(track).buffers()) {
      const channels = Array.from({ length: buffer.numberOfChannels }, (_, index) => buffer.getChannelData(index));
      const start = (timestamp - firstTime) * sampleRate;
      const end = Math.min(totalSamples, Math.ceil(start + buffer.duration * sampleRate));
      for (let sample = Math.max(windowStart, Math.ceil(start)); sample < end; sample += 1) {
        while (sample >= windowStart + samplesPerWindow) await finishWindow();
        const source = (sample - start) * buffer.sampleRate / sampleRate;
        const left = Math.min(Math.floor(source), buffer.length - 1);
        const right = Math.min(left + 1, buffer.length - 1);
        const mix = source - left;
        let mono = 0;
        for (const channel of channels) mono += channel[left] * (1 - mix) + channel[right] * mix;
        window[sample - windowStart] = mono / channels.length;
        if (Math.abs(mono) > 0.0001) hasAudio = true;
      }
    }
    if (hasAudio) await finishWindow();
    if (!segments.length) throw new Error("No speech was found in this recording.");
    segments.sort((a, b) => a.start - b.start);
    return { name: file.name, size: file.size, duration, segments };
  } finally {
    worker?.terminate();
    input.dispose();
  }
}
