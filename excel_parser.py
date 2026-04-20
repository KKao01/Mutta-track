"""
Excel 解析模組

欄位對應 (依 91APP「▲物流查詢系統專用▲」匯出欄位)：
  1. 訂單編號
  2. 出貨日期
  3. 建立時間
  4. 手機
  5. 物流選擇
  6. 物流編號

處理邏輯：
  - 手機：去除非數字字元
  - 日期：嘗試多種格式解析
  - 物流編號：大寫、去空白
  - 重複處理（core decision）：
    - 訂單號 + 物流號都相同 → 重複略過
    - 訂單號相同但物流號不同 → 更新（覆蓋物流編號與出貨日期）
    - 訂單號全新 → 新增
  - 寬鬆模式：每行獨立 try/except，錯的記 log 到 failed 計數
"""
import io
import re
from datetime import datetime
from typing import Dict, List, Tuple

import pandas as pd
from sqlalchemy.orm import Session

from models import Order


# 必要欄位名（Excel 第一列的中文欄位標題）
REQUIRED_COLUMNS = [
    "訂單編號", "出貨日期", "建立時間", "手機", "物流選擇", "物流編號"
]


def _clean_phone(raw) -> str:
    """手機：去除所有非數字字元"""
    if raw is None or pd.isna(raw):
        return ""
    return re.sub(r"\D", "", str(raw))


def _clean_tracking(raw) -> str:
    """物流編號：大寫、去空白"""
    if raw is None or pd.isna(raw):
        return ""
    return str(raw).strip().upper()


def _parse_datetime(raw) -> datetime:
    """
    日期解析。支援的格式：
      - "2026-04-17 15:10:34"
      - "2026/04/17 15:10:34"
      - pandas Timestamp
      - datetime.datetime
    """
    if raw is None or pd.isna(raw):
        raise ValueError("日期欄位為空")

    # pandas 通常會自動轉 Timestamp
    if isinstance(raw, pd.Timestamp):
        return raw.to_pydatetime()
    if isinstance(raw, datetime):
        return raw

    s = str(raw).strip()
    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y/%m/%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y/%m/%d %H:%M",
        "%Y-%m-%d",
        "%Y/%m/%d",
    ):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue

    raise ValueError(f"無法解析日期格式：{s}")


def parse_excel(file_bytes: bytes) -> Tuple[List[Dict], List[str]]:
    """
    讀取 Excel 並回傳：
      - rows: List[Dict] 可匯入的資料
      - errors: List[str] 錯誤訊息（每筆失敗一則）
    """
    errors: List[str] = []
    rows: List[Dict] = []

    try:
        df = pd.read_excel(io.BytesIO(file_bytes), dtype=object)
    except Exception as e:
        errors.append(f"無法讀取 Excel 檔案：{e}")
        return rows, errors

    # 檢查欄位完整性
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        errors.append(f"Excel 缺少必要欄位：{', '.join(missing)}")
        return rows, errors

    for idx, row in df.iterrows():
        row_num = idx + 2  # Excel 行號 (1 為標題列、資料從第 2 列開始)
        try:
            order_no = str(row["訂單編號"]).strip() if not pd.isna(row["訂單編號"]) else ""
            if not order_no:
                raise ValueError("訂單編號為空")

            phone = _clean_phone(row["手機"])
            if not phone:
                raise ValueError("手機欄位為空")

            tracking_no = _clean_tracking(row["物流編號"])
            if not tracking_no:
                raise ValueError("物流編號為空")

            ship_date = _parse_datetime(row["出貨日期"])
            create_time = _parse_datetime(row["建立時間"])

            logistics_type = (
                str(row["物流選擇"]).strip()
                if not pd.isna(row["物流選擇"])
                else ""
            )

            rows.append({
                "order_no": order_no,
                "phone": phone,
                "tracking_no": tracking_no,
                "ship_date": ship_date,
                "create_time": create_time,
                "logistics_type": logistics_type,
            })
        except Exception as e:
            errors.append(f"第 {row_num} 列：{e}")

    return rows, errors


def import_rows(db: Session, rows: List[Dict]) -> Dict[str, int]:
    """
    把解析完的 rows 寫進資料庫。

    重複處理邏輯：
      - 訂單號 + 物流號都相同 → skip (重複略過)
      - 訂單號相同、物流號不同 → update (分批出貨補寄)
      - 全新訂單號 → insert
    """
    inserted = 0
    updated = 0
    skipped = 0

    for data in rows:
        existing = db.query(Order).filter(Order.order_no == data["order_no"]).first()

        if existing is None:
            # 新增
            db.add(Order(**data))
            inserted += 1
        else:
            if existing.tracking_no == data["tracking_no"]:
                # 訂單號 + 物流號都相同 → skip
                skipped += 1
            else:
                # 分批出貨補寄 → 更新物流編號、出貨日期、其他欄位也一併覆蓋
                existing.tracking_no = data["tracking_no"]
                existing.ship_date = data["ship_date"]
                existing.create_time = data["create_time"]
                existing.phone = data["phone"]
                existing.logistics_type = data["logistics_type"]
                updated += 1

    db.commit()

    return {
        "inserted": inserted,
        "updated": updated,
        "skipped": skipped,
    }
