"""
Penn World Table (PWT) 数据采集模块

从 PWT 官网 CSV 直链下载并解析。
支持本地缓存，避免重复下载。
"""

import logging
from pathlib import Path
from typing import Optional

import pandas as pd
import yaml

from . import utils

logger = logging.getLogger(__name__)


def load_config() -> dict:
    config_path = Path(__file__).parent.parent / "config" / "sources.yaml"
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def fetch(output_dir: Optional[Path] = None, config: Optional[dict] = None) -> pd.DataFrame:
    """
    下载并解析 Penn World Table 数据。

    Returns:
        DataFrame with columns: [country_code, country_name, year, variable_name, value, source]
    """
    if config is None:
        config = load_config()

    pwt_config = config["penn_world_table"]
    url = pwt_config["url"]
    fallback_urls = [
        "https://dataverse.nl/api/access/datafile/354025",
        "https://www.rug.nl/ggdc/productivity/pwt/pwt100.xlsx",
        "https://dataverse.nl/dataset.xhtml?persistentId=doi:10.34894/E2MSCQ",
    ]
    rename_map = pwt_config["rename_map"]
    year_start = config["year_start"]
    year_end = config["year_end"]

    if output_dir is None:
        output_dir = Path(__file__).parent.parent / "output" / "raw"
    output_dir.mkdir(parents=True, exist_ok=True)

    local_path = output_dir / "penn_world_table.csv"

    # 下载（如无缓存）
    df = utils.download_csv(fallback_urls[0], local_path, skip_rows=pwt_config.get("skip_rows", 0))

    if df is None or df.empty:
        logger.error("PWT 数据下载失败")
        return pd.DataFrame(columns=["country_code", "country_name", "year", "variable_name", "value", "source"])

    logger.info(f"PWT 原始数据: {df.shape[0]} 行, {df.shape[1]} 列")

    # 重命名列
    df = df.rename(columns=rename_map)

    # 确定关键列
    rename_cols = {v: k for k, v in rename_map.items()}  # reverse map for reference
    code_col = "country_code" if "country_code" in df.columns else None
    name_col = "country_name" if "country_name" in df.columns else None
    year_col = "year" if "year" in df.columns else None

    if code_col is None or year_col is None:
        logger.error(f"PWT 缺少必要列: country_code={code_col}, year={year_col}")
        available = list(df.columns[:10])
        logger.error(f"前10列: {available}")
        return pd.DataFrame(columns=["country_code", "country_name", "year", "variable_name", "value", "source"])

    # 筛选年份
    df["year"] = pd.to_numeric(df["year"], errors="coerce")
    df = df[(df["year"] >= year_start) & (df["year"] <= year_end)].copy()

    # 确定哪些列是数据列（排除 id 列）
    id_cols = {code_col, name_col, year_col} - {None}
    value_cols = [c for c in df.columns if c not in id_cols]

    # 转长格式
    id_vars = list(id_cols)
    df_long = df.melt(
        id_vars=id_vars,
        value_vars=value_cols,
        var_name="variable_name",
        value_name="value",
    )

    df_long["source"] = "PWT"

    # 标准化列名
    df_long = df_long.rename(columns={code_col: "country_code"})
    if name_col and name_col != "country_name":
        df_long = df_long.rename(columns={name_col: "country_name"})
    elif name_col is None:
        df_long["country_name"] = df_long["country_code"]

    # 确保列存在
    for col in ["country_name"]:
        if col not in df_long.columns:
            df_long[col] = None

    df_long["value"] = pd.to_numeric(df_long["value"], errors="coerce")

    result = df_long[["country_code", "country_name", "year", "variable_name", "value", "source"]]

    # 保存加工后数据
    processed_dir = Path(__file__).parent.parent / "output" / "processed"
    processed_dir.mkdir(parents=True, exist_ok=True)
    result.to_csv(processed_dir / "pwt_processed.csv", index=False)

    logger.info(f"PWT 处理完成: {len(result)} 条记录, {result['variable_name'].nunique()} 个变量")
    return result


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    df = fetch()
    print(f"PWT 采集完成: {len(df)} 条记录")
    print(df.head())
