import os
import asyncio
import logging
import importlib
import pkgutil
from fastapi import FastAPI, APIRouter
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.db.session import init_db, SessionLocal
import app.api.v1 as v1_pkg

_logger = logging.getLogger("lotoquant")

try:
    init_db()
except Exception as db_init_err:
    _logger.warning(f"Aviso ao inicializar tabelas: {db_init_err}")

app = FastAPI(
    title=getattr(settings, "APP_NAME", "LotoQuant API"),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

main_router = getattr(v1_pkg, "api_router", None) or getattr(v1_pkg, "router", None)
if isinstance(main_router, APIRouter):
    app.include_router(main_router, prefix="/api/v1")
else:
    for _, mod_name, _ in pkgutil.iter_modules(v1_pkg.__path__):
        try:
            mod = importlib.import_module(f"app.api.v1.{mod_name}")
            sub_router = getattr(mod, "router", None)
            if isinstance(sub_router, APIRouter):
                app.include_router(sub_router, prefix="/api/v1")
        except Exception as route_err:
            _logger.error(f"Erro ao carregar rota {mod_name}: {route_err}")

@app.get("/")
@app.get("/health")
def health_check():
    return {"status": "ok", "env": "vercel" if os.getenv("VERCEL") else "local"}

@app.get("/api/v1/cron/sync")
def cron_sync_all(modality: str | None = None, backfill: int = 5, backfill_older: bool = False):
    """Atualiza resultados da Caixa, calibra os motores e gera palpites do dia."""
    from datetime import date
    from app.core.modalities import MODALITIES
    from app.services.caixa_sync import CaixaSyncService
    from app.engine.calibrator import DynamicCalibrator
    from app.services.daily_pipeline import DailyPipelineService

    db = SessionLocal()
    try:
        if modality:
            if modality not in MODALITIES:
                return {"status": "error", "detail": f"Modalidade '{modality}' inválida."}
            sync_svc = CaixaSyncService(db)
            if backfill_older:
                from sqlalchemy import func, select
                from app.models.lottery import DrawResult
                spec = MODALITIES[modality]
                min_local = db.execute(
                    select(func.min(DrawResult.contest_number)).where(DrawResult.modality == modality)
                ).scalar_one_or_none()
                if not min_local:
                    inserted = sync_svc.sync_modality(modality, max_backfill=backfill)
                else:
                    end_c = min_local - 1
                    start_c = max(1, end_c - backfill + 1)
                    inserted = 0
                    for c in range(end_c, start_c - 1, -1):
                        raw = sync_svc.fetch_contest(spec.api_slug, c)
                        if not raw:
                            continue
                        rec = sync_svc._parse(modality, raw)
                        if rec:
                            db.add(rec)
                            inserted += 1
                    db.commit()
            else:
                inserted = sync_svc.sync_modality(modality, max_backfill=backfill)
            calibrator = DynamicCalibrator(db)
            cal_ok = calibrator.calibrate_modality(modality)
            pipeline = DailyPipelineService(db)
            pick = pipeline.generate_daily_pick_for_modality(modality, date.today())
            return {
                "status": "synced",
                "modality": modality,
                "inserted": inserted,
                "calibrated": bool(cal_ok),
                "daily_pick_ready": bool(pick),
            }

        pipeline = DailyPipelineService(db)
        result = pipeline.run_full_daily_cycle(backfill=backfill)
        return {"status": "synced", **result}
    finally:
        db.close()

async def _safe_background_sync():
    await asyncio.sleep(5)
    while True:
        try:
            await cron_sync_all()
        except Exception as e:
            _logger.error(f"Erro ciclo auto-sync: {e}")
        await asyncio.sleep(900)

@app.on_event("startup")
async def _start_bg_worker():
    if not os.getenv("VERCEL"):
        asyncio.create_task(_safe_background_sync())
