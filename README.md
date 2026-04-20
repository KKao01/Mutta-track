# MUTTA 貨態查詢系統

讓顧客輸入收件人手機就能查到物流編號,一鍵複製並跳轉到 7-11 / 順豐官方貨態查詢頁。

---

## 🏗️ 系統架構

**單體 FastAPI + SQLite 應用**,部署在 Railway。

```
顧客 → /track         公開,無需密碼
開發者 → /admin       Basic Auth 保護
```

### 技術棧

- **後端**:Python 3.12 + FastAPI + SQLAlchemy
- **資料庫**:SQLite(Railway Volume 持久化)
- **Excel 解析**:pandas + openpyxl
- **排程**:APScheduler(每日 00:00 清理 30 天前資料)
- **前端**:原生 HTML + Tailwind(CDN)

---

## 📁 專案結構

```
mutta-track/
├── main.py              FastAPI 入口 + API 路由
├── database.py          SQLAlchemy engine
├── models.py            資料表定義(Order, Setting)
├── schemas.py           Pydantic 回應模型
├── auth.py              單一密碼認證
├── excel_parser.py      Excel 解析與匯入邏輯
├── cleanup.py           每日自動清理
├── seed.py              首次啟動塞預設值
├── requirements.txt
├── Procfile             Railway 啟動指令
├── railway.toml         Railway 設定
├── static/
│   ├── track.html       顧客查詢頁
│   └── admin.html       開發者後台
└── .env.example
```

---

## 🚀 Railway 部署步驟

### 1. 把這個 repo push 到你的 GitHub

### 2. 在 Railway 建立新專案
1. New Project → Deploy from GitHub repo → 選這個 repo
2. Railway 會自動偵測 Python 並使用 NIXPACKS builder

### 3. 設定環境變數(Service → Variables)
```
DATA_DIR=/data
ADMIN_PASSWORD_INIT=你的初始密碼
```

### 4. 掛載持久化 Volume(重要!)
Service → Settings → Volumes → New Volume
- Mount Path: `/data`
- Size: 1GB 就夠(可之後擴充)

**沒掛 Volume 的話,每次 deploy 資料庫會重置!**

### 5. 取得網址
Service → Settings → Networking → Generate Domain
- 例如 `mutta-track-production.up.railway.app`
- `/` 會跳到 `/admin`(需密碼)
- `/track` 是顧客頁(公開)

### 6. 首次登入後立即改密碼
- 瀏覽器打開 `/admin`
- 輸入帳號(任意)+ 初始密碼
- 點右上角「改密碼」修改

---

## 💻 本地開發

```bash
# 安裝依賴
pip install -r requirements.txt

# 啟動(預設 port 8000)
uvicorn main:app --reload --port 8000
```

開啟瀏覽器:
- 顧客頁:http://localhost:8000/track
- 後台:http://localhost:8000/admin
- API 文件:http://localhost:8000/docs

預設密碼:`mutta2026`(或 `.env` 設定的 `ADMIN_PASSWORD_INIT`)

---

## 📊 API 端點

### 公開
| Method | Path | 說明 |
|---|---|---|
| GET | `/api/query?phone=xxx` | 顧客用手機查訂單 |
| GET | `/track` | 顧客查詢頁 HTML |
| GET | `/health` | Healthcheck |

### 需 Basic Auth(密碼)
| Method | Path | 說明 |
|---|---|---|
| POST | `/api/upload` | 上傳 Excel |
| GET | `/api/stats` | 資料庫狀態 |
| GET | `/api/settings` | 讀取物流網址 |
| PUT | `/api/settings/url_711` | 更新 7-11 網址 |
| PUT | `/api/settings/url_sf` | 更新順豐網址 |
| PUT | `/api/settings/password` | 改密碼 |
| GET | `/admin` | 後台頁 HTML |

---

## 📝 Excel 格式規範

從 91APP 後台匯出訂單時,匯出欄位選 **「《▲物流查詢系統專用▲》」**。
該欄位組需在 91APP 後台預先設好,包含:

| 順序 | 欄位名稱 |
|---|---|
| 1 | 訂單編號 |
| 2 | 出貨日期 |
| 3 | 建立時間 |
| 4 | 手機 |
| 5 | 物流選擇 |
| 6 | 物流編號 |

### 重複處理邏輯
- 訂單號 + 物流編號都相同 → **略過**
- 訂單號相同、物流編號不同 → **更新**(分批出貨補寄)
- 全新訂單號 → **新增**

### 物流編號前綴判斷
- `R` 開頭 12 碼 → 7-11
- `SF` 開頭 15 碼 → 順豐

---

## 🔧 維運

- **自動清理**:每日 00:00(台北時間)清除 30 天前出貨紀錄
- **資料庫路徑**:`$DATA_DIR/mutta_track.db`
- **備份**:目前未實作自動備份。需要時請從 Railway Volume 手動下載

---

## 🐛 疑難排解

### Q:部署後打不開 /admin
檢查:環境變數 `DATA_DIR` 是否設為 `/data`,且 Volume 已掛 `/data`

### Q:上傳 Excel 失敗
- 確認從 91APP 匯出時選了「《▲物流查詢系統專用▲》」欄位組
- 檔案格式必須是 `.xlsx`,不能是 `.csv`

### Q:顧客查不到資料
- 確認後台有上傳過該日期的 Excel
- 確認訂單出貨日未超過 30 天(超過會被自動清理)

---

© 2026 MUTTA · v1.0.0
