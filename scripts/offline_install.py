"""离线安装器：绕过 files.pythonhosted.org 的限速。

本机网络下 pip 有两个问题：
    1. 国内镜像的索引页 pip 解析不出任何版本（JSON simple API 不兼容）
    2. 官方源能解析，但文件服务器被限速到 ~21KB/s

做法：让 pip 只做依赖解析（--dry-run --report），拿到每个包的直链后
把域名换成清华镜像再并行下载，最后 --no-index 离线安装。清华实测 9MB/s。

用法:
    python scripts/offline_install.py duckdb fastapi uvicorn
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

MIRROR = "https://pypi.tuna.tsinghua.edu.cn"
UPSTREAM = "https://files.pythonhosted.org"


def _resolve(requirements: list[str], workdir: Path) -> list[tuple[str, str]]:
    report = workdir / "report.json"
    cmd = [
        sys.executable, "-m", "pip", "install", "--dry-run", "--ignore-installed",
        "--report", str(report), *requirements,
    ]
    print(f"[1/3] 解析依赖: {' '.join(requirements)}")
    subprocess.run(cmd, check=True, capture_output=True, text=True)

    data = json.loads(report.read_text(encoding="utf-8"))
    targets: list[tuple[str, str]] = []
    for item in data["install"]:
        url = item["download_info"]["url"]
        if not url.startswith("http"):
            continue  # 本地文件跳过
        filename = urllib.parse.urlparse(url).path.rsplit("/", 1)[-1]
        targets.append((filename, url.replace(UPSTREAM, MIRROR)))
    print(f"      需下载 {len(targets)} 个包")
    return targets


def _download(item: tuple[str, str], outdir: Path) -> str:
    filename, url = item
    dest = outdir / filename
    if dest.exists():
        return f"缓存 {filename}"
    subprocess.run(
        ["curl", "-sS", "--fail", "--max-time", "180", "-o", str(dest), url],
        check=True,
    )
    return f"下载 {filename}"


def main() -> int:
    requirements = sys.argv[1:]
    if not requirements:
        print(__doc__)
        return 2

    workdir = Path(tempfile.gettempdir()) / "pip_offline"
    wheels = workdir / "wheels"
    wheels.mkdir(parents=True, exist_ok=True)

    targets = _resolve(requirements, workdir)
    if not targets:
        print("没有需要下载的文件，直接安装")
    else:
        print(f"[2/3] 从清华镜像并行下载 {len(targets)} 个包")
        with ThreadPoolExecutor(max_workers=8) as pool:
            for msg in pool.map(lambda t: _download(t, wheels), targets):
                print("      ", msg)

    print("[3/3] 离线安装")
    cmd = [
        sys.executable, "-m", "pip", "install", "--no-index",
        f"--find-links={wheels}", *requirements,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    print(result.stdout[-2000:] if result.stdout else "")
    if result.returncode != 0:
        print(result.stderr[-2000:])
        return result.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
