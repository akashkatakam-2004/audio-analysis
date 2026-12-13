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

This checkout runs on localhost. A Vercel and Railway deployment needs a hosted API URL or proxy, a configured allowed web origin, and persistent Railway storage for recordings, reports, and the Whisper model. Verify a two-hour test file on the deployed backend before depending on long recordings.
