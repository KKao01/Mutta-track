"""
資料庫連線設定

SQLite 路徑策略：
- 本地開發：./data/mutta_track.db
- Railway 部署：/data/mutta_track.db（掛載持久化 volume）

用 DATA_DIR 環境變數控制。Railway 上設 DATA_DIR=/data，並在 Railway Volume 掛 /data。
"""
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# 資料庫存放位置（Railway Volume 路徑）
DATA_DIR = os.getenv("DATA_DIR", "./data")
os.makedirs(DATA_DIR, exist_ok=True)

DB_PATH = os.path.join(DATA_DIR, "mutta_track.db")
SQLALCHEMY_DATABASE_URL = f"sqlite:///{DB_PATH}"

# check_same_thread=False 讓 FastAPI 的多 worker 可共用 connection
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    echo=False,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    """FastAPI dependency - 取得 DB session，結束自動關閉"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
