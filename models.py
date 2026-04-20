"""
資料表定義

orders 表：出貨紀錄
  - order_no: 訂單編號 (PK, 防重複用)
  - phone: 收件人手機 (純數字 10 碼)
  - tracking_no: 物流編號 (R 開頭=7-11, SF 開頭=順豐)
  - ship_date: 出貨日期 (DATETIME, 排序與清理用)
  - create_time: 訂單建立時間 (DATETIME, 進度條顯示用)
  - logistics_type: 配送方式 (7-11 純取貨 / 7-11 取貨付款 / 宅配)

settings 表：系統設定
  - key: 設定鍵 (url_711, url_sf, admin_password)
  - value: 設定值
  - updated_at: 最後修改時間
"""
from datetime import datetime
from sqlalchemy import Column, String, DateTime, Index
from database import Base


class Order(Base):
    __tablename__ = "orders"

    # 訂單編號做 PK (處理分批出貨：同訂單號出現時會覆蓋更新物流編號)
    order_no = Column(String, primary_key=True, index=True)

    phone = Column(String, index=True, nullable=False)  # 10 碼純數字
    tracking_no = Column(String, nullable=False)
    ship_date = Column(DateTime, nullable=False)
    create_time = Column(DateTime, nullable=False)
    logistics_type = Column(String, nullable=True)

    # 建立時間（系統紀錄用，不同於 create_time 訂單建立時間）
    imported_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        # 加速「用手機查詢，按出貨日排序」
        Index("idx_phone_ship_date", "phone", "ship_date"),
    )


class Setting(Base):
    __tablename__ = "settings"

    key = Column(String, primary_key=True)
    value = Column(String, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
