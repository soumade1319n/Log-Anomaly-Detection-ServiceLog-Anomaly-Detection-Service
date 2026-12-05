"""FastAPI entrypoint for Log Anomaly Detection Service."""

from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from backend.app.config import settings
from backend.app.predictor import AnomalyService
from backend.app.schemas import (
    HealthResponse,
    MetricsResponse,
    PredictLinesRequest,
    PredictResponse,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("log_anomaly_api")


def create_app(artifacts_dir: Path | None = None) -> FastAPI:
    resolved_artifacts = artifacts_dir or settings.artifacts_dir

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logger.info("Loading model and Drain3 artifacts from %s", resolved_artifacts)
        app.state.service = AnomalyService(resolved_artifacts)
        logger.info(
            "Loaded model=%s version=%s templates=%d",
            app.state.service.selected_model,
            app.state.service.model_version,
            app.state.service.parser.num_templates,
        )
        yield

    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        description="Parses HDFS logs with Drain3 and scores block sessions for anomalies.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_latency_logger(request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        latency_ms = (time.perf_counter() - start) * 1000.0
        response.headers["X-Process-Time-Ms"] = f"{latency_ms:.2f}"
        logger.info(
            "%s %s -> %d (%.2f ms)",
            request.method,
            request.url.path,
            response.status_code,
            latency_ms,
        )
        return response

    def _get_service(request: Request) -> AnomalyService:
        service = getattr(request.app.state, "service", None)
        if service is None:
            raise HTTPException(status_code=503, detail="Model service is not initialized.")
        return service

    @app.get("/health", response_model=HealthResponse, tags=["system"])
    async def health(request: Request) -> HealthResponse:
        return _get_service(request).get_health()

    @app.get("/metrics", response_model=MetricsResponse, tags=["evaluation"])
    async def metrics(request: Request) -> dict:
        return _get_service(request).get_metrics()

    @app.post("/predict", response_model=PredictResponse, tags=["inference"])
    async def predict_file(
        request: Request,
        file: Annotated[UploadFile, File(description="HDFS log file (.log or .txt, max 20 MB)")],
    ) -> PredictResponse:
        filename = (file.filename or "").strip()
        suffix = Path(filename).suffix.lower()
        if suffix not in settings.allowed_extensions:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file type '{suffix or 'unknown'}'. Allowed: .log, .txt",
            )

        content_length = request.headers.get("content-length")
        if (
            content_length
            and content_length.isdigit()
            and int(content_length) > settings.max_upload_bytes + 1024 * 64
        ):
            raise HTTPException(
                status_code=413,
                detail="Uploaded file exceeds the 20 MB size limit.",
            )

        raw_bytes = await file.read(settings.max_upload_bytes + 1)
        await file.close()

        if len(raw_bytes) > settings.max_upload_bytes:
            raise HTTPException(
                status_code=413,
                detail="Uploaded file exceeds the 20 MB size limit.",
            )
        if not raw_bytes.strip():
            raise HTTPException(status_code=400, detail="Uploaded log file is empty.")

        text = raw_bytes.decode("utf-8", errors="replace")
        lines = text.splitlines()
        return _get_service(request).predict_lines(lines)

    @app.post("/predict/lines", response_model=PredictResponse, tags=["inference"])
    async def predict_lines(
        request: Request,
        payload: PredictLinesRequest,
    ) -> PredictResponse:
        total_bytes = sum(len(line.encode("utf-8", errors="replace")) for line in payload.lines)
        if total_bytes > settings.max_upload_bytes:
            raise HTTPException(
                status_code=413,
                detail="Log payload exceeds the 20 MB size limit.",
            )
        return _get_service(request).predict_lines(payload.lines)

    return app


app = create_app()

