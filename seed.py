"""
首次啟動時初始化 settings 表

預設值：
  - admin_password: mutta2026 (第一次登入必須立刻改)
  - url_711: 7-11 官方貨態查詢頁
  - url_sf: 順豐官方貨態查詢頁
"""
import os
from sqlalchemy.orm import Session
from models import Setting

DEFAULT_SETTINGS = {
    "admin_password": os.getenv("ADMIN_PASSWORD_INIT", "mutta2026"),
    "url_711": "https://eservice.7-11.com.tw/e-tracking/search.aspx",
    "url_sf": "https://htm.sf-express.com/tw/tc/dynamic_function/waybill/",
}


def seed_settings(db: Session):
    """對每個 default key 檢查是否存在，不存在才插入 (不覆蓋用戶改過的值)"""
    for key, value in DEFAULT_SETTINGS.items():
        exists = db.query(Setting).filter(Setting.key == key).first()
        if not exists:
            db.add(Setting(key=key, value=value))
    db.commit()


def get_setting(db: Session, key: str, default: str = "") -> str:
    setting = db.query(Setting).filter(Setting.key == key).first()
    return setting.value if setting else default


def set_setting(db: Session, key: str, value: str):
    setting = db.query(Setting).filter(Setting.key == key).first()
    if setting:
        setting.value = value
    else:
        setting = Setting(key=key, value=value)
        db.add(setting)
    db.commit()
    db.refresh(setting)
    return setting
