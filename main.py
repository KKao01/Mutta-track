"""
MUTTA 貨態查詢系統 — FastAPI 主程式

API 路由：
  公開：
    GET  /api/query?phone=xxxx     顧客查詢訂單
    GET  /track                     顧客查詢頁 (HTML)

  需密碼（Basic Auth）：
    POST /api/upload                上傳 Excel
    GET  /api/stats                 資料庫狀態
    GET  /api/settings              讀取物流網址
    PUT  /api/settings/url_711      更新 7-11 網址
    PUT  /api/settings/url_sf       更新 順豐 網址
    PUT  /api/settings/password     更改密碼

  後台頁：
    GET  /admin                     開發者後台 (HTML, 瀏覽器會彈密碼輸入)
    GET  /                          預設導向 /admin
"""
import os
from datetime import datetime
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Request
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func
from sqlalchemy.orm import Session

from database import engine, get_db, SessionLocal
from models import Base, Order, Setting
from schemas import (
    QueryResponse, OrderResponse, UploadResponse, StatsResponse,
    SettingsResponse, UpdateUrlRequest, UpdatePasswordRequest,
)
from auth import verify_admin
from seed import seed_settings, get_setting, set_setting
from excel_parser import parse_excel, import_rows
from cleanup import cleanup_job, cleanup_expired_orders

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger


# ======================================================================
# 啟動生命週期：建表、塞預設設定、啟動排程器
# ======================================================================
scheduler = BackgroundScheduler(timezone="Asia/Taipei")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 建表
    Base.metadata.create_all(bind=engine)

    # 塞預設 settings
    db = SessionLocal()
    try:
        seed_settings(db)
    finally:
        db.close()

    # 啟動每日 00:00 清理排程
    scheduler.add_job(
        cleanup_job,
        CronTrigger(hour=0, minute=0),
        id="daily_cleanup",
        replace_existing=True,
    )
    scheduler.start()
    print(f"[startup] 系統就緒 - DB: {engine.url}")

    yield

    # shutdown
    scheduler.shutdown(wait=False)


app = FastAPI(title="MUTTA 貨態查詢系統", lifespan=lifespan)

# 靜態檔案 (CSS/JS/images) - 若之後需要
STATIC_DIR = Path(__file__).parent / "static"
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ======================================================================
# 工具函式
# ======================================================================
def _classify_carrier(tracking_no: str) -> str:
    """7-11 = R/T 開頭 12 碼、順豐 = SF 開頭、其他 = other"""
    if not tracking_no:
        return "other"
    t = tracking_no.strip().upper()
    if t.startswith("SF"):
        return "sf"
    if t[:1] in ("R", "T") and len(t) == 12 and t[1:].isdigit():
        return "711"
    return "other"


def _order_to_response(order: Order, url_711: str, url_sf: str) -> OrderResponse:
    carrier = _classify_carrier(order.tracking_no)
    redirect_url = url_711 if carrier == "711" else (url_sf if carrier == "sf" else "")
    return OrderResponse(
        order_no=order.order_no,
        tracking_no=order.tracking_no,
        ship_date=order.ship_date,
        create_time=order.create_time,
        logistics_type=order.logistics_type or "",
        carrier=carrier,
        redirect_url=redirect_url,
    )


def _get_last_updated(db: Session) -> str:
    """回傳資料庫內最新出貨日 YYYY-MM-DD，無資料時 None"""
    latest = db.query(func.max(Order.ship_date)).scalar()
    return latest.strftime("%Y-%m-%d") if latest else None


# ======================================================================
# 公開 API
# ======================================================================
@app.get("/api/query", response_model=QueryResponse)
def query_orders(phone: str, db: Session = Depends(get_db)):
    """
    顧客查詢：用手機號碼找所有訂單

    - 手機會自動去除非數字字元
    - 排序：出貨日期舊 → 新
    - 訂單號不會重複（DB 層已經去重 by PK）
    """
    import re
    clean_phone = re.sub(r"\D", "", phone or "")

    if not clean_phone:
        return QueryResponse(found=False, count=0, orders=[])

    orders = (
        db.query(Order)
        .filter(Order.phone == clean_phone)
        .order_by(Order.ship_date.asc())
        .all()
    )

    if not orders:
        return QueryResponse(found=False, count=0, orders=[])

    url_711 = get_setting(db, "url_711")
    url_sf = get_setting(db, "url_sf")

    return QueryResponse(
        found=True,
        count=len(orders),
        orders=[_order_to_response(o, url_711, url_sf) for o in orders],
    )


# ======================================================================
# 需認證的 API
# ======================================================================
@app.post("/api/upload", response_model=UploadResponse)
async def upload_excel(
    file: UploadFile = File(...),
    _admin: str = Depends(verify_admin),
    db: Session = Depends(get_db),
):
    """上傳 Excel、解析、匯入、同時執行一次自動清理"""
    if not file.filename or not file.filename.lower().endswith((".xlsx", ".xls")):
        raise HTTPException(400, "請上傳 .xlsx 或 .xls 檔案")

    contents = await file.read()
    rows, errors = parse_excel(contents)

    # 匯入資料庫（只有 rows 非空才進 DB，避免 commit 空交易）
    if rows:
        stats = import_rows(db, rows)
    else:
        stats = {"inserted": 0, "updated": 0, "skipped": 0}

    # 順手清理過期資料
    cleaned = cleanup_expired_orders(db)

    # 總數
    total = db.query(Order).count()
    last_updated = _get_last_updated(db)

    return UploadResponse(
        success=True,
        inserted=stats["inserted"],
        updated=stats["updated"],
        skipped=stats["skipped"],
        cleaned=cleaned,
        total=total,
        failed=len(errors),
        errors=errors[:20],  # 最多回 20 筆錯誤訊息，避免爆量
        filename=file.filename,
        last_updated=last_updated,
    )


@app.get("/api/stats", response_model=StatsResponse)
def get_stats(
    _admin: str = Depends(verify_admin),
    db: Session = Depends(get_db),
):
    """資料庫狀態"""
    total = db.query(Order).count()
    return StatsResponse(
        total=total,
        last_updated=_get_last_updated(db),
        retention_days=30,
    )


@app.get("/api/settings", response_model=SettingsResponse)
def get_settings(
    _admin: str = Depends(verify_admin),
    db: Session = Depends(get_db),
):
    """讀取物流網址"""
    url_711_row = db.query(Setting).filter(Setting.key == "url_711").first()
    url_sf_row = db.query(Setting).filter(Setting.key == "url_sf").first()

    return SettingsResponse(
        url_711=url_711_row.value if url_711_row else "",
        url_sf=url_sf_row.value if url_sf_row else "",
        url_711_updated=url_711_row.updated_at if url_711_row else None,
        url_sf_updated=url_sf_row.updated_at if url_sf_row else None,
    )


@app.put("/api/settings/url_711")
def update_url_711(
    body: UpdateUrlRequest,
    _admin: str = Depends(verify_admin),
    db: Session = Depends(get_db),
):
    set_setting(db, "url_711", body.url)
    return {"success": True, "url": body.url}


@app.put("/api/settings/url_sf")
def update_url_sf(
    body: UpdateUrlRequest,
    _admin: str = Depends(verify_admin),
    db: Session = Depends(get_db),
):
    set_setting(db, "url_sf", body.url)
    return {"success": True, "url": body.url}


@app.put("/api/settings/password")
def update_password(
    body: UpdatePasswordRequest,
    _admin: str = Depends(verify_admin),
    db: Session = Depends(get_db),
):
    """改密碼：需要提供當前密碼做二次確認"""
    import secrets
    current_stored = get_setting(db, "admin_password")
    if not secrets.compare_digest(body.current_password, current_stored):
        raise HTTPException(403, "當前密碼不正確")
    set_setting(db, "admin_password", body.new_password)
    return {"success": True, "message": "密碼已更新，下次請求需使用新密碼"}


# ======================================================================
# HTML 頁面路由
# ======================================================================
def _serve_html(path: str) -> HTMLResponse:
    file_path = STATIC_DIR / path
    if not file_path.exists():
        raise HTTPException(404, f"Page not found: {path}")
    return HTMLResponse(file_path.read_text(encoding="utf-8"))


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(url="/admin")


@app.get("/admin", include_in_schema=False)
def admin_page(_admin: str = Depends(verify_admin)):
    """開發者後台 HTML - 需密碼"""
    return _serve_html("admin.html")


@app.get("/track", include_in_schema=False)
def track_page():
    """顧客查詢頁 HTML - 公開"""
    return _serve_html("track.html")


# Healthcheck for Railway
@app.get("/health", include_in_schema=False)
def health():
    return {"status": "ok", "time": datetime.now().isoformat()}
