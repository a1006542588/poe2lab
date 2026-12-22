"""PoE2 Foundry 公网多人版 FastAPI 主应用入口。"""
from __future__ import annotations

import asyncio
import logging
import os
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from engine.agent import ROOT
from server.atlas import get_atlas_db
from server.bootstrap import init_db_and_seed
from server.config import settings
from server.routers import admin_routes, atlas_routes, auth_routes, chat_routes, community_routes, craft_sim_routes, desktop_sync_routes, player_tools_routes, pob2_routes, rag_routes, tools_share_routes, user_routes, wishlist_routes, workshop_routes

WEB_DIR = ROOT / "web"
STATIC_DIR = WEB_DIR / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)
DOWNLOADS_DIR = ROOT / "downloads"
DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
INDEX_HTML = WEB_DIR / "index.html"
ADMIN_HTML = WEB_DIR / "admin.html"
SHARE_HTML = WEB_DIR / "share.html"

MARKET_REFRESH_INTERVAL_SEC = max(300, int(os.environ.get("MARKET_REFRESH_INTERVAL_SEC", "1800")))
MARKET_AUTO_STATE: dict[str, float | str] = {
    "interval_sec": MARKET_REFRESH_INTERVAL_SEC,
    "last_auto_ok_ts": 0.0,
    "next_refresh_ts": 0.0,
    "last_error": "",
}

CN_MARKET_REFRESH_INTERVAL_SEC = max(600, int(os.environ.get("CN_MARKET_REFRESH_INTERVAL_SEC", "1800")))
CN_MARKET_AUTO_STATE: dict[str, float | str | bool] = {
    "enabled": bool(
        (os.environ.get("CN_MARKET_API_TOKEN") or "").strip()
        or (os.environ.get("CN_POESESSID") or "").strip()
    ),
    "provider": "",
    "interval_sec": CN_MARKET_REFRESH_INTERVAL_SEC,
    "last_auto_ok_ts": 0.0,
    "next_refresh_ts": 0.0,
    "cookie_expired": False,
    "token_expires_at": "",
    "last_error": "",
}


async def _cn_market_auto_refresh_loop():
    """后台定时自动同步腾讯国服实盘行情（优先国服 577 项实盘接口，每 30 分钟自动刷新）。"""
    from server.cn_market import (
        CNAuthExpiredError,
        get_cn_market_api_base,
        get_cn_market_api_token,
        refresh_cn_market_cache,
    )
    from server.poe_ninja import load_cn_market_cache

    log = logging.getLogger(__name__)
    await asyncio.sleep(10)
    while True:
        api_tok = ""
        api_base = ""
        try:
            api_tok = await asyncio.to_thread(get_cn_market_api_token)
            api_base = await asyncio.to_thread(get_cn_market_api_base)
        except Exception:
            api_tok = (os.environ.get("CN_MARKET_API_TOKEN") or "").strip()
            api_base = (os.environ.get("CN_MARKET_API_BASE") or "").strip()
        sid = (os.environ.get("CN_POESESSID") or "").strip()
        has_api = bool(api_tok and api_base)
        has_source = bool(has_api or sid)
        CN_MARKET_AUTO_STATE["enabled"] = has_source
        CN_MARKET_AUTO_STATE["provider"] = "cn_live_api" if has_api else ("qq_trade" if sid else "")
        if not has_source:
            await asyncio.sleep(120)
            continue
        try:
            snap = load_cn_market_cache()
            age = time.time() - float(snap.get("updated_at") or 0)
            stale_provider = bool(has_api and snap.get("provider") != "cn_live_api")
            if (not snap.get("available")) or stale_provider or age >= CN_MARKET_REFRESH_INTERVAL_SEC - 90:
                refreshed = await asyncio.to_thread(
                    refresh_cn_market_cache,
                    poesessid=sid,
                    cn_api_token=api_tok if has_api else "",
                )
                CN_MARKET_AUTO_STATE["last_auto_ok_ts"] = float(refreshed.get("updated_at") or time.time())
                CN_MARKET_AUTO_STATE["provider"] = str(refreshed.get("provider") or CN_MARKET_AUTO_STATE["provider"])
                CN_MARKET_AUTO_STATE["cookie_expired"] = False
                CN_MARKET_AUTO_STATE["last_error"] = ""
                log.info(
                    "腾讯国服实盘行情自动同步完成 [%s]：%s（1D=%sE, %d 项实盘）",
                    refreshed.get("provider") or "cn",
                    refreshed.get("league"),
                    (refreshed.get("rates") or {}).get("divine_to_exalted"),
                    refreshed.get("item_count", 0),
                )
            else:
                CN_MARKET_AUTO_STATE["last_auto_ok_ts"] = float(snap.get("updated_at") or time.time())
                CN_MARKET_AUTO_STATE["provider"] = str(snap.get("provider") or CN_MARKET_AUTO_STATE["provider"])
                CN_MARKET_AUTO_STATE["cookie_expired"] = False
        except asyncio.CancelledError:
            break
        except CNAuthExpiredError as ae:
            CN_MARKET_AUTO_STATE["cookie_expired"] = True
            CN_MARKET_AUTO_STATE["last_error"] = str(ae)[:200]
            log.warning("国服物价源凭证已失效，保留旧缓存等待更新：%s", ae)
        except Exception as exc:
            CN_MARKET_AUTO_STATE["last_error"] = str(exc)[:200]
            log.warning("腾讯国服行情后台自动刷新失败（已保留旧缓存）：%s", exc)
        CN_MARKET_AUTO_STATE["next_refresh_ts"] = time.time() + CN_MARKET_REFRESH_INTERVAL_SEC
        try:
            await asyncio.sleep(CN_MARKET_REFRESH_INTERVAL_SEC)
        except asyncio.CancelledError:
            break


async def _market_auto_refresh_loop():
    """后台定时自动同步国际服 poe.ninja 实时市价（默认每 30 分钟，不阻塞请求）。"""
    from server.poe_ninja import load_poe_ninja_cache, refresh_poe_ninja_cache

    log = logging.getLogger(__name__)
    # 启动后稍候 8 秒，若缓存超过 30 分钟则立即静默补刷一次
    await asyncio.sleep(8)
    while True:
        try:
            atlas = get_atlas_db()
            snap = load_poe_ninja_cache(atlas, auto_refresh=False)
            age = time.time() - float(snap.get("updated_at") or 0)
            if age >= MARKET_REFRESH_INTERVAL_SEC - 30 or not snap.get("items"):
                refreshed = await asyncio.to_thread(refresh_poe_ninja_cache, atlas)
                MARKET_AUTO_STATE["last_auto_ok_ts"] = float(refreshed.get("updated_at") or time.time())
                MARKET_AUTO_STATE["last_error"] = ""
                log.info("国际服实时市价自动同步完成：%s（%d 项）", refreshed.get("league"), refreshed.get("item_count", 0))
            else:
                MARKET_AUTO_STATE["last_auto_ok_ts"] = float(snap.get("updated_at") or time.time())
        except asyncio.CancelledError:
            break
        except Exception as exc:
            MARKET_AUTO_STATE["last_error"] = str(exc)[:200]
            log.warning("国际服实时市价后台自动刷新失败（已保留旧缓存）：%s", exc)
        MARKET_AUTO_STATE["next_refresh_ts"] = time.time() + MARKET_REFRESH_INTERVAL_SEC
        try:
            await asyncio.sleep(MARKET_REFRESH_INTERVAL_SEC)
        except asyncio.CancelledError:
            break


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db_and_seed()
    get_atlas_db()
    try:
        from server.rag_engine import get_rag_stats, get_rag_vector_space
        get_rag_stats()
        get_rag_vector_space()
    except Exception:
        logging.getLogger(__name__).exception("RAG 预热失败，服务以降级模式启动")
    market_task = asyncio.create_task(_market_auto_refresh_loop())
    cn_market_task = asyncio.create_task(_cn_market_auto_refresh_loop())
    try:
        yield
    finally:
        for _t in (market_task, cn_market_task):
            _t.cancel()
            try:
                await _t
            except asyncio.CancelledError:
                pass


app = FastAPI(
    title="流放实验室",
    version="7.0.0",
    docs_url=None,
    redoc_url=None,
    lifespan=lifespan,
)

app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=4)
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^https?://(127\.0\.0\.1|localhost)(:\d+)?$",
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.mount("/downloads", StaticFiles(directory=str(DOWNLOADS_DIR)), name="downloads")

app.include_router(auth_routes.router)
app.include_router(atlas_routes.router)
app.include_router(user_routes.router)
app.include_router(chat_routes.router)
app.include_router(craft_sim_routes.router)
app.include_router(pob2_routes.router)
app.include_router(tools_share_routes.router)
app.include_router(player_tools_routes.router)
app.include_router(rag_routes.router)
app.include_router(workshop_routes.router)
app.include_router(desktop_sync_routes.router)
app.include_router(wishlist_routes.router)
app.include_router(wishlist_routes.admin_router)
app.include_router(community_routes.router)
app.include_router(community_routes.admin_router)
app.include_router(admin_routes.router)


@app.get("/api/health")
def health():
    atlas = get_atlas_db()
    rag_chunks = 0
    try:
        from server.rag_engine import get_rag_stats
        rag_chunks = int(get_rag_stats().get("total_chunks") or 0)
    except Exception:
        pass
    return {
        "ok": bool(atlas.mods and atlas.skills and atlas.uniques and rag_chunks),
        "site_name": settings.site_name,
        "mods": len(atlas.mods),
        "uniques": len(atlas.uniques),
        "skills": len(atlas.skills),
        "rag_chunks": rag_chunks,
    }


@app.get("/favicon.ico", include_in_schema=False)
def serve_favicon():
    ico = STATIC_DIR / "favicon.ico"
    if not ico.exists():
        raise HTTPException(status_code=404, detail="favicon not found")
    return FileResponse(str(ico), media_type="image/x-icon")


@app.get("/", response_class=HTMLResponse)
@app.get("/index.html", response_class=HTMLResponse)
def serve_index():
    if not INDEX_HTML.exists():
        raise HTTPException(status_code=404, detail="前端页面 web/index.html 尚未生成")
    return HTMLResponse(INDEX_HTML.read_text(encoding="utf-8"))


@app.get("/admin", response_class=HTMLResponse)
def serve_admin():
    if not ADMIN_HTML.exists():
        raise HTTPException(status_code=404, detail="管理后台页面 web/admin.html 尚未生成")
    return HTMLResponse(ADMIN_HTML.read_text(encoding="utf-8"))


@app.get("/s/{share_id}", response_class=HTMLResponse)
def serve_share_page(share_id: str):
    if not SHARE_HTML.exists():
        raise HTTPException(status_code=404, detail="分享页面 web/share.html 尚未生成")
    return HTMLResponse(SHARE_HTML.read_text(encoding="utf-8"))


def run_server():
    import uvicorn

    uvicorn.run(
        "server.main:app",
        host=settings.host,
        port=settings.port,
        reload=False,
        access_log=False,
        proxy_headers=True,
        forwarded_allow_ips="127.0.0.1,::1",
    )


if __name__ == "__main__":
    run_server()
