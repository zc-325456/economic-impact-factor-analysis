"""
工具函数集合

包括 CSV 下载、缓存、日志等通用功能。
"""

import hashlib
import logging
from pathlib import Path
from typing import Optional

import pandas as pd
import requests

logger = logging.getLogger(__name__)


def download_csv(
    url: str,
    local_path: Path,
    skip_rows: int = 0,
    force: bool = False,
    **read_csv_kwargs,
) -> Optional[pd.DataFrame]:
    """
    下载 CSV 文件到本地缓存并读取。
    如果本地已有缓存且不强制刷新，直接读取缓存。

    Args:
        url: CSV 文件 URL
        local_path: 本地缓存路径
        skip_rows: 跳过前 N 行
        force: 是否强制重新下载

    Returns:
        DataFrame 或 None（失败时）
    """
    if local_path.exists() and not force:
        logger.info(f"读取本地缓存: {local_path}")
    else:
        logger.info(f"下载数据: {url}")
        try:
            resp = requests.get(url, timeout=120, headers={"User-Agent": "Mozilla/5.0"})
            resp.raise_for_status()
            local_path.parent.mkdir(parents=True, exist_ok=True)
            local_path.write_bytes(resp.content)
            logger.info(f"已保存到: {local_path} ({len(resp.content):,} bytes)")
        except requests.RequestException as e:
            logger.error(f"下载失败: {e}")
            if local_path.exists():
                logger.info("使用已有缓存文件")
            else:
                return None

    try:
        df = pd.read_csv(local_path, skiprows=skip_rows, low_memory=False, **read_csv_kwargs)
        return df
    except Exception as e:
        logger.error(f"读取 CSV 失败: {e}")
        return None


def cache_key(*args) -> str:
    """生成缓存键"""
    raw = "|".join(str(a) for a in args)
    return hashlib.md5(raw.encode()).hexdigest()


def standardize_country_code(code: str) -> str:
    """标准化国家代码为 ISO 3 位字母"""
    if not code:
        return ""
    code = code.strip().upper()
    return code
