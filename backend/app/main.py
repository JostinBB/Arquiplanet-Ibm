from uuid import UUID, uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.core.router import router as core_router
from app.apus.router import router as apu_router
from app.budgets.router import router as budget_router
from app.projects.router import project_router, unit_router
from app.resources.router import router as resource_router
from app.locations.router import router as location_router
from app.inventory.router import router as inventory_router, warehouse_router
from app.schedules.router import calendar_router, router as schedule_router
from app.execution.router import router as execution_router
from app.analytics.router import router as analytics_router
from app.clients.router import router as client_router
from app.templates.router import router as template_router
from app.documents.router import router as document_router


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_error_handlers(app)

    @app.middleware("http")
    async def add_correlation_id(request: Request, call_next):
        requested_id = request.headers.get("x-correlation-id")
        try:
            correlation_id = UUID(requested_id) if requested_id else uuid4()
        except ValueError:
            correlation_id = uuid4()
        request.state.correlation_id = correlation_id
        response = await call_next(request)
        response.headers["x-correlation-id"] = str(correlation_id)
        return response

    @app.get("/health", tags=["system"])
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "arquiplanet-costos"}

    app.include_router(core_router, prefix=settings.api_prefix)
    app.include_router(client_router, prefix=settings.api_prefix)
    app.include_router(template_router, prefix=settings.api_prefix)
    app.include_router(project_router, prefix=settings.api_prefix)
    app.include_router(unit_router, prefix=settings.api_prefix)
    app.include_router(resource_router, prefix=settings.api_prefix)
    app.include_router(location_router, prefix=settings.api_prefix)
    app.include_router(apu_router, prefix=settings.api_prefix)
    app.include_router(budget_router, prefix=settings.api_prefix)
    app.include_router(warehouse_router, prefix=settings.api_prefix)
    app.include_router(inventory_router, prefix=settings.api_prefix)
    app.include_router(calendar_router, prefix=settings.api_prefix)
    app.include_router(schedule_router, prefix=settings.api_prefix)
    app.include_router(execution_router, prefix=settings.api_prefix)
    app.include_router(analytics_router, prefix=settings.api_prefix)
    app.include_router(document_router, prefix=settings.api_prefix)

    return app


app = create_app()
