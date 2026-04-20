"""
單一密碼認證

設計：密碼存在 settings 表的 admin_password key。
HTTP Basic Auth: username 可以是任意值 (忽略)、password 才驗證。

Authorization header 格式：Basic <base64(user:password)>
"""
import secrets
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from sqlalchemy.orm import Session
from database import get_db
from seed import get_setting

security = HTTPBasic()


def verify_admin(
    credentials: HTTPBasicCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """驗證管理員密碼。username 忽略、只比對 password。"""
    stored_password = get_setting(db, "admin_password", "")

    if not stored_password:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="系統尚未初始化密碼",
        )

    # secrets.compare_digest 可避免時序攻擊
    if not secrets.compare_digest(credentials.password, stored_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="密碼錯誤",
            headers={"WWW-Authenticate": "Basic"},
        )

    return credentials.username
