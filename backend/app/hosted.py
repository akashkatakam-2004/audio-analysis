from urllib.parse import urlsplit

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .routers.audio_summary import HOSTED_WEB_ORIGIN, SESSION_HEADER, router


origin = urlsplit(HOSTED_WEB_ORIGIN)
local_test = origin.scheme == "http" and origin.hostname in {"localhost", "127.0.0.1"}
if not origin.hostname or (origin.scheme != "https" and not local_test) or origin.path or origin.query or origin.fragment:
    raise RuntimeError("Set AUDIO_SUMMARY_WEB_ORIGIN to the exact frontend origin.")

app = FastAPI(title="Audio Summary", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[HOSTED_WEB_ORIGIN],
    allow_methods=["GET", "PUT", "POST", "DELETE"],
    allow_headers=["Content-Type", SESSION_HEADER],
)

hosted_router = APIRouter()
hosted_router.routes.extend(route for route in router.routes if route.endpoint.__name__ != "upload")
app.include_router(hosted_router)


@app.get("/api/health", include_in_schema=False)
def health():
    return {"status": "ok"}
