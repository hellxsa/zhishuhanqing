"""FastAPI 应用入口。

启动:
    .venv/Scripts/python.exe backend/main.py
或:
    .venv/Scripts/python.exe -m uvicorn app.main:app --app-dir backend --reload
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# 支持直接 `python backend/main.py` 运行
BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi import FastAPI  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

from app.api.routes import router  # noqa: E402
from app.core.config import ROOT  # noqa: E402
from app.jobs.snapshot import start as start_snapshot_job  # noqa: E402

app = FastAPI(title="A股研究终端", version="0.1.0", docs_url="/api/docs")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)

# 优先使用 Vite 构建产物，其次退回内置单页
_DIST = ROOT / "frontend" / "dist"
_WEB = ROOT / "web"
_STATIC = _DIST if (_DIST / "index.html").exists() else _WEB

if _STATIC.exists():
    # 挂在根路径，html=True 自动把 / 映射到 index.html，
    # 同时覆盖 favicon、assets 等静态资源；API 路由已先行注册，不受影响。
    app.mount("/", StaticFiles(directory=str(_STATIC), html=True), name="static")


def main() -> None:
    import uvicorn

    # 端口可用环境变量 GUPIAO_PORT 覆盖，默认 5555
    port = int(os.environ.get("GUPIAO_PORT", "5555"))
    start_snapshot_job(interval=60)
    print("盘后快照任务: 已启动（交易日 15:05~15:20 自动落库）")
    print(f"静态目录: {_STATIC if _STATIC.exists() else '未找到，仅提供 API'}")
    print(f"接口文档: http://127.0.0.1:{port}/api/docs")
    print(f"前端页面: http://127.0.0.1:{port}/")
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="info")


if __name__ == "__main__":
    main()
