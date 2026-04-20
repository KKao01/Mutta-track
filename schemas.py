"""
API 回應 schema 定義
"""
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class OrderResponse(BaseModel):
    """顧客查詢單筆訂單"""
    order_no: str
    tracking_no: str
    ship_date: datetime
    create_time: datetime
    logistics_type: Optional[str] = ""
    carrier: str  # "711" 或 "sf" 或 "other"
    redirect_url: str  # 該物流對應的查詢網址

    class Config:
        from_attributes = True


class QueryResponse(BaseModel):
    """顧客查詢 API 回應"""
    found: bool
    count: int
    orders: List[OrderResponse]


class UploadResponse(BaseModel):
    """Excel 上傳結果"""
    success: bool
    inserted: int
    updated: int
    skipped: int
    cleaned: int
    total: int
    failed: int
    errors: List[str] = []
    filename: str = ""
    last_updated: Optional[str] = None  # 資料庫內最新出貨日 "YYYY-MM-DD"


class StatsResponse(BaseModel):
    """資料庫狀態"""
    total: int
    last_updated: Optional[str] = None  # "YYYY-MM-DD" 或 None
    retention_days: int = 30


class SettingsResponse(BaseModel):
    url_711: str
    url_sf: str
    url_711_updated: Optional[datetime] = None
    url_sf_updated: Optional[datetime] = None


class UpdateUrlRequest(BaseModel):
    url: str = Field(..., min_length=8)


class UpdatePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=4)
