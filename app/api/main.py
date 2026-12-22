"""FastAPI application entry point."""

from fastapi import FastAPI

from app.api.runs import router

app = FastAPI(
    title="Topology-Aware Multi-Camera Re-ID API",
    version="0.1.0",
)


@app.get("/health", tags=["system"])
def health() -> dict[str, str]:
    """Return service availability without requiring database connectivity."""
    return {"status": "ok", "service": "backend"}


app.include_router(router)
