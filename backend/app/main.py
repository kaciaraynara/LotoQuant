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
async def cron_sync_all():
    """Endpoint chamado automaticamente pelo Vercel Cron para atualizar resultados e calibrar."""
    from app.core.modalities import MODALITIES
    from app.engine.calibrator import DynamicCalibrator
    try:
        from app.services.caixa_sync import sync_modality_draws
    except Exception:
        sync_modality_draws = None

    db = SessionLocal()
    updated = []
    try:
        calibrator = DynamicCalibrator(db)
        for slug in MODALITIES.keys():
            try:
                if sync_modality_draws:
                    await sync_modality_draws(db, slug)
                calibrator.calibrate_modality(slug)
                updated.append(slug)
            except Exception as err:
                _logger.warning(f"Cron sync {slug}: {err}")
    finally:
        db.close()
    return {"status": "synced", "modalities": updated}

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
