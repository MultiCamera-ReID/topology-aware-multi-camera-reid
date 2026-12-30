"""FastAPI application entry point."""

from contextlib import asynccontextmanager
from uuid import UUID

from fastapi import Depends, FastAPI, Request

from app.api.access import authorize, router as access
from app.api.archive_imports import import_loop
from app.api.archive_imports import router as archive_imports
from app.api.archive_journey import router as archive_journey
from app.api.archive_processing import router as archive_processing
from app.api.archive_review import router as archive_review
from app.api.archive_search import router as archive_search
from app.api.archive_setup import router as archive_setup
from app.api.cache import maintenance_loop as cache_maintenance_loop
from app.api.cache import router as cache
from app.api.discovery import router as discovery
from app.api.images import router as images
from app.api.indexing import router as indexing
from app.api.indexing import scheduler_loop as indexing_scheduler_loop
from app.api.maps import router as maps
from app.api.match_review import router as match_review
from app.api.on_demand import router as on_demand
from app.api.playback import router as playback
from app.api.processing import router as processing
from app.api.registry import require_site
from app.api.registry import router as registry
from app.api.runs import SessionDep, router
from app.api.search_photos import photos
from app.api.search_photos import router as search_photos
from app.api.search_plans import router as search_plans
from app.api.semantic import router as semantic
from app.api.sessions import router as sessions
from app.api.topology_config import router as topology_config
from app.api.topology_generation import generation_loop
from app.api.topology_generation import router as topology_generation
from app.api.topology_updates import router as topology_updates
from app.api.topology_updates import updates_loop


@asynccontextmanager
async def lifespan(_app):
    import threading

    stop = threading.Event()
    thread = threading.Thread(
        target=indexing_scheduler_loop,
        args=(stop,),
        name="archive-index-scheduler",
        daemon=True,
    )
    cache_thread = threading.Thread(
        target=cache_maintenance_loop,
        args=(stop,),
        name="archive-cache-maintenance",
        daemon=True,
    )
    thread.start()
    cache_thread.start()
    import_thread = threading.Thread(
        target=import_loop, args=(stop,), name="guided-archive-imports", daemon=True
    )
    import_thread.start()
    map_thread = threading.Thread(
        target=generation_loop, args=(stop,), name="archive-map-generation", daemon=True
    )
    map_thread.start()
    updates_thread = threading.Thread(
        target=updates_loop, args=(stop,), name="archive-map-updates", daemon=True
    )
    updates_thread.start()

    def expire_photos():
        while not stop.wait(10):
            photos.sweep()

    photo_thread = threading.Thread(target=expire_photos, daemon=True)
    photo_thread.start()
    try:
        yield
    finally:
        stop.set()
        photo_thread.join(timeout=5)
        photos.reset()
        thread.join(timeout=5)
        cache_thread.join(timeout=5)
        import_thread.join(timeout=5)
        map_thread.join(timeout=5)
        updates_thread.join(timeout=5)


def enforce_site_access(request: Request, db: SessionDep) -> None:
    """Enforce explicit site classification on every /v2/sites/{site} route."""
    raw = request.path_params.get("site")
    if raw is None or not request.url.path.startswith("/v2/sites/"):
        return
    try:
        site_id = raw if isinstance(raw, UUID) else UUID(str(raw))
    except ValueError:
        return
    require_site(db, site_id)


app = FastAPI(
    title="Topology-Aware Multi-Camera Re-ID API",
    version="0.1.0",
    lifespan=lifespan,
    dependencies=[Depends(authorize), Depends(enforce_site_access)],
)


@app.get("/health", tags=["system"])
def health() -> dict[str, str]:
    """Return service availability without requiring database connectivity."""
    return {"status": "ok", "service": "backend"}


app.include_router(access)
app.include_router(router)
app.include_router(registry)
app.include_router(discovery)
app.include_router(maps)
app.include_router(match_review)
app.include_router(sessions)
app.include_router(processing)
app.include_router(playback)
app.include_router(images)

app.include_router(semantic)
app.include_router(topology_config)
app.include_router(topology_generation)
app.include_router(topology_updates)
app.include_router(on_demand)
app.include_router(search_plans)
app.include_router(search_photos)
app.include_router(archive_processing)
app.include_router(archive_search)
app.include_router(archive_journey)
app.include_router(archive_review)
app.include_router(archive_setup)
app.include_router(archive_imports)
app.include_router(indexing)
app.include_router(cache)
