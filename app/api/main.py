from fastapi import FastAPI
from app.api.routers import ingestion, search, metadata

app = FastAPI(
    title="Topology-Aware Multi-Camera Re-ID API",
    version="0.1.0",
)

app.include_router(metadata.router, prefix="/api/v1")
app.include_router(ingestion.router, prefix="/api/v1")
app.include_router(search.router, prefix="/api/v1")

@app.get("/health", tags=["system"])
def health() -> dict[str, str]:
    """Return service availability without requiring database connectivity."""
    return {"status": "ok", "service": "backend"}
