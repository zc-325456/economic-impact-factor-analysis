"""
多源数据合并器

以 country_code × year 为键，将各数据源的长格式数据合并为宽格式面板。
处理变量名冲突，按配置的优先级覆盖。
"""

import logging
from pathlib import Path
from typing import Optional

import pandas as pd
import yaml

logger = logging.getLogger(__name__)


def load_config() -> dict:
    config_path = Path(__file__).parent.parent / "config" / "sources.yaml"
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def merge_sources(
    source_dfs: dict[str, pd.DataFrame],
    config: Optional[dict] = None,
) -> pd.DataFrame:
    """
    合并多个数据源的长格式 DataFrame 为宽格式面板。

    Args:
        source_dfs: {source_name: DataFrame}，每个 DataFrame 含
                    [country_code, country_name, year, variable_name, value, source]
        config: 配置字典

    Returns:
        宽格式 DataFrame: index=[country_code, country_name, year], columns=variable_name
    """
    if config is None:
        config = load_config()

    priority = config.get("merge", {}).get("priority", {})
    max_missing = config.get("quality", {}).get("max_missing_ratio", 0.80)

    all_dfs = []

    for source_name, df in source_dfs.items():
        if df is None or df.empty:
            logger.info(f"跳过空数据源: {source_name}")
            continue

        # 添加源优先级
        df = df.copy()
        df["source_priority"] = priority.get(source_name, 50)
        all_dfs.append(df)
        logger.info(f"合并 {source_name}: {len(df)} 条记录")

    if not all_dfs:
        logger.error("没有可合并的数据")
        return pd.DataFrame()

    # 合并所有长格式数据
    combined = pd.concat(all_dfs, ignore_index=True)
    logger.info(f"合并后总记录数: {len(combined)}")

    # 去重: 相同 country × year × variable 保留优先级最高（数值最小）的
    combined = combined.sort_values("source_priority").drop_duplicates(
        subset=["country_code", "year", "variable_name"],
        keep="first",
    )
    logger.info(f"去重后记录数: {len(combined)}")

    # 转宽格式
    wide = combined.pivot_table(
        index=["country_code", "country_name", "year"],
        columns="variable_name",
        values="value",
        aggfunc="first",
    ).reset_index()

    # 展平列索引
    wide.columns.name = None
    wide.columns = [str(c) for c in wide.columns]

    logger.info(f"宽格式面板: {wide.shape[0]} 行 × {wide.shape[1]} 列")

    # 删除缺失率过高的变量
    n_countries = wide["country_code"].nunique()
    drop_cols = []
    for col in wide.columns:
        if col in ["country_code", "country_name", "year"]:
            continue
        missing_ratio = wide[col].isna().mean()
        if missing_ratio > max_missing:
            drop_cols.append(col)
            logger.info(f"丢弃变量 {col} (缺失率: {missing_ratio:.1%})")

    if drop_cols:
        wide = wide.drop(columns=drop_cols)

    # 排序
    wide = wide.sort_values(["country_code", "year"]).reset_index(drop=True)

    # 整理国家名称（从各源汇总，取第一个非空值）
    country_names = combined[combined["country_name"].notna() & (combined["country_name"] != "")][
        ["country_code", "country_name"]
    ].drop_duplicates("country_code")
    name_map = dict(zip(country_names["country_code"], country_names["country_name"]))

    # 填充国家名称
    wide["country_name"] = wide["country_code"].map(name_map).fillna(wide["country_name"])

    logger.info(f"最终面板: {wide.shape[0]} 行, {wide.shape[1]-3} 个变量, {wide['country_code'].nunique()} 个国家")
    logger.info(f"变量列表: {[c for c in wide.columns if c not in ('country_code', 'country_name', 'year')]}")

    return wide


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("合并器模块已加载")
