import { env, pipeline } from "@huggingface/transformers";

env.allowLocalModels = false;
env.backends.onnx.wasm.numThreads = self.crossOriginIsolated ? Math.min(4, navigator.hardwareConcurrency || 1) : 1;

let transcriber;

async function loadTranscriber() {
  const options = {
    dtype: "q8",
    progress_callback: ({ status, progress, file }) => {
      if (status === "progress" && Number.isFinite(progress)) {
        self.postMessage({ type: "loading", progress: Math.floor(progress), file });
      } else if (status === "done") {
        self.postMessage({ type: "initializing" });
      }
    },
  };
  return pipeline("automatic-speech-recognition", "Xenova/whisper-base", { ...options, device: "wasm" });
}

self.onmessage = async ({ data }) => {
  try {
    transcriber ||= await loadTranscriber();
    self.postMessage({ type: "recognizing" });
    const maxTokens = Math.max(48, Math.ceil(data.samples.length / 16000 * 12 + 16));
    const result = await transcriber(data.samples, { return_timestamps: true, max_new_tokens: maxTokens });
    const segments = result.chunks?.length ? result.chunks : [{ timestamp: [0], text: result.text }];
    self.postMessage({ type: "result", segments });
  } catch (error) {
    self.postMessage({ type: "error", message: error.message });
  }
};
