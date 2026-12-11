import logging

try:
    import truststore

    truststore.inject_into_ssl()
except ImportError:
    pass

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from backend.core.config import get_settings
from backend.core.security import limiter
from backend.routes import approvals, integrations, tasks, workspaces

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

settings = get_settings()

app = FastAPI(
    title="ContextDrop API",
    description="Autonomous Agentic AI Workspace — Observer, Planner, and Executor Backend",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def safe_unhandled_exception_handler(request: Request, exc: Exception):
    logging.getLogger("contextdrop.api").exception("Unhandled server error on %s", request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected internal server error occurred."},
    )


@app.get("/api/health")
def health_check():
    return {"status": "ok", "service": "contextdrop-api"}


app.include_router(workspaces.router)
app.include_router(tasks.router)
app.include_router(approvals.router)
app.include_router(integrations.router)
