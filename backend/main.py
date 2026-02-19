from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from backend.api.routes import router as api_router
from backend.api.websocket import router as ws_router
from backend.core.logging import get_logger, log_event, reset_request_id, set_request_id, setup_logging


setup_logging()
logger = get_logger("http")
app = FastAPI(title="Schema-Aware UI Codegen POC", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    request_id = request.headers.get("x-request-id", "").strip() or str(uuid4())
    request_token = set_request_id(request_id)
    start = perf_counter()
    client_host = request.client.host if request.client else ""

    log_event(
        logger,
        "http_request_start",
        request_id=request_id,
        method=request.method,
        path=request.url.path,
        query=request.url.query,
        client_host=client_host,
    )
    try:
        response = await call_next(request)
    except Exception:
        duration_ms = round((perf_counter() - start) * 1000, 2)
        logger.exception(
            "http_request_error",
            extra={
                "event_data": {
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "duration_ms": duration_ms,
                }
            },
        )
        reset_request_id(request_token)
        raise

    duration_ms = round((perf_counter() - start) * 1000, 2)
    response.headers["X-Request-ID"] = request_id
    log_event(
        logger,
        "http_request_end",
        request_id=request_id,
        method=request.method,
        path=request.url.path,
        status_code=response.status_code,
        duration_ms=duration_ms,
    )
    reset_request_id(request_token)
    return response


app.include_router(api_router)
app.include_router(ws_router)
