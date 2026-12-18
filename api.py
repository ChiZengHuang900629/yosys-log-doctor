"""Local service. Never mount the checkout or log request bodies."""
import argparse
import asyncio
from contextlib import asynccontextmanager
import json
import re
from fastapi import FastAPI, Request
from fastapi.responses import Response, JSONResponse
import uvicorn
from engine import Index, ROOT, lookup
from models import Models

HOST, PORT = "127.0.0.1", 8765
ORIGINS = {f"http://{h}:{PORT}" for h in (HOST,"localhost")}
ASSETS = {"catalog.js":"text/javascript","app.js":"text/javascript","style.css":"text/css"}
LIMIT = 131072


def make_app(ai=False):
    @asynccontextmanager
    async def lifespan(app):
        if ai:
            with Models() as models:
                app.state.index = Index(models)
                yield
        else:
            yield

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    lock = asyncio.Lock()

    @app.middleware("http")
    async def private(request, call_next):
        h = request.headers
        if ("http://"+h.get("host","") not in ORIGINS or
                h.get("origin") not in (None,*ORIGINS) or
                h.get("sec-fetch-site") not in (None,"same-origin","none")):
            return Response(status_code=403)
        response = await call_next(request)
        response.headers.update({"Cache-Control":"no-store","Referrer-Policy":"no-referrer",
            "X-Content-Type-Options":"nosniff","X-Frame-Options":"DENY",
            "Cross-Origin-Resource-Policy":"same-origin"})
        return response

    @app.get("/")
    async def home():
        html = (ROOT/"index.html").read_text(encoding="utf8")
        html = html.replace("connect-src 'none'", "connect-src 'self'")
        html = html.replace('data-engine="browser"', 'data-engine="'+("ai" if ai else "local")+'"')
        return Response(html,media_type="text/html")

    @app.get("/health")
    async def health():
        return {"ready": True, "mode":"ai" if ai else "local"}

    @app.post("/api/diagnose")
    async def diagnose(request:Request):
        h = request.headers
        if h.get("content-type","").split(";")[0].strip().lower()!="application/json":
            return Response(status_code=415)
        length = h.get("content-length","")
        if not re.fullmatch("[0-9]{1,6}",length) or int(length)>LIMIT or "transfer-encoding" in h:
            return Response(status_code=413)
        try:
            data = json.loads((await request.body()).decode("utf8"))
            if not isinstance(data,dict) or set(data)!={"log"}:
                raise ValueError
            log = data["log"]
            if not isinstance(log,str) or not log.strip() or len(log)>20000 or "\0" in log:
                raise ValueError
            log.encode("utf8")
        except (ValueError, RecursionError, UnicodeError):
            return JSONResponse({"error":"請輸入 1 至 20,000 字元的純文字日誌。"},status_code=422)
        if lock.locked():
            return Response(status_code=429)
        async with lock:
            if not ai:
                return lookup(log)
            try:
                return await asyncio.to_thread(app.state.index.diagnose,log)
            except (RuntimeError, OSError, ValueError, KeyError):
                return JSONResponse({"error":"本機模型暫時無法回答，請重新啟動。"},status_code=503)

    @app.get("/{asset}")
    async def asset(asset:str):
        if asset not in ASSETS:
            return Response(status_code=404)
        return Response((ROOT/asset).read_bytes(),media_type=ASSETS[asset])

    return app


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--ai",action="store_true")
    args=parser.parse_args()
    print(f"Open http://{HOST}:{PORT} after startup. Ctrl+C to stop.")
    uvicorn.run(make_app(args.ai),host=HOST,port=PORT,access_log=False,proxy_headers=False,
                limit_concurrency=12,timeout_keep_alive=3,h11_max_incomplete_event_size=16384)
