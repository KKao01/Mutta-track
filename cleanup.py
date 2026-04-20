"""
自動清理：每日 00:00 刪除 30 天前出貨的訂單

規則：以 ship_date 為準。超過 30 天 (= 今天 - 30 天) 的訂單永久刪除。
"""
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from database import SessionLocal
from models import Order

RETENTION_DAYS = 30


def cleanup_expired_orders(db: Session = None) -> int:
    """刪除 ship_date < 30 天前的訂單，回傳刪除筆數"""
    own_session = db is None
    if own_session:
        db = SessionLocal()

    try:
        cutoff = datetime.now() - timedelta(days=RETENTION_DAYS)
        count = db.query(Order).filter(Order.ship_date < cutoff).delete(synchronize_session=False)
        db.commit()
        return count
    except Exception as e:
        db.rollback()
        raise
    finally:
        if own_session:
            db.close()


def cleanup_job():
    """APScheduler 每日呼叫的 job。印 log 追蹤。"""
    try:
        deleted = cleanup_expired_orders()
        print(f"[cleanup] {datetime.now().isoformat()} - 刪除 {deleted} 筆過期訂單")
    except Exception as e:
        print(f"[cleanup] 失敗：{e}")
