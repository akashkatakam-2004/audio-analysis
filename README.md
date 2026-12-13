# Audio Summary

Upload an audio recording to get a timestamped transcript, an overview, detailed notes, and extracted facts. Completed reports can be viewed in Telugu, copied, or downloaded.

## Run locally

From `backend`, create and activate a Python 3.12 virtual environment. Install the dependencies and start the API.

```sh
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8080
```

From `web`, install dependencies and start the frontend.

```sh
npm ci
npm run dev -- --host 127.0.0.1
```

Open `http://127.0.0.1:5173` and enter an NVIDIA API key in the app. The backend keeps the key in memory. Faster Whisper runs on the backend CPU and downloads its model on first use. The app sends transcript and report text to NVIDIA for report generation and Telugu translation. Use non-confidential material with NVIDIA’s free endpoint.

## Deployment

The hosted version transcribes on the user’s device. It uses a browser worker to decode and transcribe 30-second windows. It sends only the timestamped transcript to Railway. The browser downloads the Whisper model on first use. A current desktop browser with a supported audio decoder is recommended for long recordings.

1. Add a Railway service from this repository. Set its root directory to `/backend` so it uses `backend/Dockerfile`. Keep one replica and set the health check path to `/api/health`.
2. Attach a Railway volume at `/data` for saved transcripts and reports. Set `AUDIO_SUMMARY_WEB_ORIGIN` to the exact HTTPS origin of the Vercel production site, without a path. Generate a Railway domain for the service.
3. Import the repository in Vercel, select Vite, and set the root directory to `web`. Set `VITE_HOSTED_API_URL` to the Railway HTTPS origin and build the frontend again whenever that URL changes.
4. Open the deployed site and enter an NVIDIA API key. Verify a short recording, report generation, a reload, and Telugu translation. Test a representative two-hour file on the target browser before relying on long recordings.

The hosted backend keeps NVIDIA keys in memory. Service restarts or sleep can require entering the key again. Existing reports are accessible from the browser that created them while its site data and the Railway volume are retained. Use test recordings without personal or confidential information with the NVIDIA prototype endpoint.
