import sys
import traceback
from pathlib import Path
from urllib.parse import parse_qs, urlencode

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

try:
    from app.main import app as fastapi_app

    class VercelPathRestoreMiddleware:
        def __init__(self, inner_app):
            self.inner_app = inner_app

        async def __call__(self, scope, receive, send):
            if scope.get("type") == "http":
                raw_qs = scope.get("query_string", b"").decode("utf-8", errors="ignore")
                params = parse_qs(raw_qs, keep_blank_values=True)
                if "__path" in params:
                    original_path = params.pop("__path")[0]
                    if not original_path.startswith("/"):
                        original_path = "/" + original_path
                    scope = dict(scope)
                    scope["path"] = original_path
                    scope["raw_path"] = original_path.encode("utf-8")
                    clean_qs = urlencode(params, doseq=True).encode("utf-8")
                    scope["query_string"] = clean_qs
            await self.inner_app(scope, receive, send)

    app = VercelPathRestoreMiddleware(fastapi_app)

except Exception as boot_err:
    from fastapi import FastAPI
    from fastapi.responses import JSONResponse

    err_trace = traceback.format_exc()
    app = FastAPI()

    @app.api_route("/{full_path:path}", methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"])
    def boot_error_handler(full_path: str):
        return JSONResponse(
            status_code=500,
            content={
                "error": "BOOT_FAILED",
                "detail": str(boot_err),
                "traceback": err_trace,
            },
        )