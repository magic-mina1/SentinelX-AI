"""FastAPI application entrypoint."""

from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import api_router
from app.core.config import get_settings
from app.core.database import Base, engine
from app.core.errors import register_exception_handlers
from app.core.rate_limit import RateLimiter
from app.core.security import resolve_client_ip
from app.core.seed import ensure_demo_users


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    if settings.database_url.startswith("sqlite"):
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    await ensure_demo_users()
    yield
    await engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    docs_enabled = not (
        settings.app_env.strip().casefold() == "production" and not settings.enable_docs_in_prod
    )
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        openapi_url=f"{settings.api_v1_prefix}/openapi.json" if docs_enabled else None,
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        lifespan=lifespan,
    )

    app.state.rate_limiter = RateLimiter()

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def attach_request_id(request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or f"req_{uuid4().hex[:12]}"
        request.state.request_id = req_id
        path = request.url.path
        if (
            settings.rate_limit_enabled
            and path.startswith(f"{settings.api_v1_prefix}/")
            and request.method != "OPTIONS"
        ):
            ip = resolve_client_ip(request, settings)
            allowed, retry_after = app.state.rate_limiter.hit(
                f"api:{ip}",
                limit=settings.api_rate_limit_requests,
                window_seconds=settings.api_rate_limit_window_seconds,
            )
            if not allowed:
                return JSONResponse(
                    status_code=429,
                    headers={"Retry-After": str(retry_after)},
                    content={
                        "error": {
                            "code": "RATE_LIMITED",
                            "message": "Too many requests. Please retry later.",
                            "details": [{"retry_after_seconds": retry_after}],
                            "request_id": req_id,
                        }
                    },
                )
        response = await call_next(request)
        response.headers["X-Request-ID"] = req_id
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if not request.url.path.startswith(("/docs", "/redoc")):
            response.headers.setdefault(
                "Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'"
            )
        response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
        path = request.url.path
        protected_prefix = f"{settings.api_v1_prefix}/"
        if path.startswith((f"{protected_prefix}auth/", f"{protected_prefix}reports/")):
            response.headers["Cache-Control"] = "no-store"
        return response

    register_exception_handlers(app)
    app.include_router(api_router, prefix=settings.api_v1_prefix)
    return app


app = create_app()
