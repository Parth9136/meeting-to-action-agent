from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import meetings
from app.config import settings
from app.db import init_db

app = FastAPI(title="Meeting-to-Action Agent", version="1.0.0")

origins = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup() -> None:
    init_db()


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "mock_jira": settings.JIRA_MOCK, "mock_slack": settings.SLACK_MOCK}


app.include_router(meetings.router)
