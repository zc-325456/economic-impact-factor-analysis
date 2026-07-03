"""
数据质量校验器

检查完整性、范围合理性和异常值。
"""

import logging
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd
import yaml

logger = logging.getLogger(__name__)


def load_config() -> dict:
    config_path = Path(__file__).parent.parent / "config" / "sources.yaml"
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def validate(df: pd.DataFrame, config: Optional[dict] = None) -> dict:
    """
    对宽格式面板数据执行质量校验。

    Args:
        df: 宽格式面板数据
        config: 配置

    Returns:
        包含质量报告的字典
    """
    if config is None:
        config = load_config()

    quality_config = config.get("quality", {})
    outlier_z = quality_config.get("outlier_zscore", 3.5)
    growth_min = quality_config.get("growth_min", -50)
    growth_max = quality_config.get("growth_max", 50)

    report = {
        "shape": {"rows": df.shape[0], "columns": df.shape[1]},
        "countries": int(df["country_code"].nunique()),
        "years": {"min": int(df["year"].min()), "max": int(df["year"].max())},
        "variable_missing": {},
        "outliers": {},
        "range_issues": {},
        "warnings": [],
    }

    value_cols = [c for c in df.columns if c not in ("country_code", "country_name", "year")]

    # 1. 各变量缺失率
    for col in value_cols:
        missing_ratio = df[col].isna().mean()
        report["variable_missing"][col] = round(missing_ratio, 4)

    # 2. 异常值检测（Z-score 方法）
    for col in value_cols:
        vals = df[col].dropna()
        if len(vals) < 10:
            continue
        z_scores = np.abs((vals - vals.mean()) / vals.std())
        outlier_mask = z_scores > outlier_z
        n_outliers = outlier_mask.sum()
        if n_outliers > 0:
            report["outliers"][col] = {
                "n": int(n_outliers),
                "ratio": round(n_outliers / len(vals), 4),
                "threshold": outlier_z,
            }

    # 3. 范围检查
    if "gdp_growth" in df.columns:
        out_of_range = df[
            (df["gdp_growth"] < growth_min) | (df["gdp_growth"] > growth_max)
        ]
        if not out_of_range.empty:
            report["range_issues"]["gdp_growth"] = {
                "n": len(out_of_range),
                "threshold": f"[{growth_min}, {growth_max}]",
                "examples": out_of_range[["country_code", "year", "gdp_growth"]].head(5).to_dict("records"),
            }

    if "inflation" in df.columns:
        high_inf = df[df["inflation"] > 200]
        if not high_inf.empty:
            report["range_issues"]["inflation"] = {
                "n": len(high_inf),
                "note": "高通胀年份（>200%）",
                "examples": high_inf[["country_code", "year", "inflation"]].head(5).to_dict("records"),
            }

    # 4. 汇总警告
    high_missing_vars = [
        (k, v) for k, v in report["variable_missing"].items() if v > 0.5
    ]
    if high_missing_vars:
        for var, ratio in high_missing_vars[:5]:
            report["warnings"].append(f"变量 '{var}' 缺失率 {ratio:.0%}")

    if report["outliers"]:
        n_vars_with_outliers = len(report["outliers"])
        report["warnings"].append(f"{n_vars_with_outliers} 个变量含异常值")

    logger.info(f"校验完成: {len(value_cols)} 个变量, {len(report['warnings'])} 条警告")
    return report


def print_report(report: dict):
    """友好打印质量报告"""
    print(f"\n{'='*60}")
    print(f"数据质量报告")
    print(f"{'='*60}")
    print(f"面板: {report['shape']['rows']} 行 × {report['shape']['columns']} 列")
    print(f"国家数: {report['countries']}")
    print(f"年份范围: {report['years']['min']} — {report['years']['max']}")

    print(f"\n--- 缺失率 Top 10 ---")
    sorted_missing = sorted(
        report["variable_missing"].items(), key=lambda x: -x[1]
    )[:10]
    for var, ratio in sorted_missing:
        bar = "█" * int(ratio * 20) + "░" * (20 - int(ratio * 20))
        print(f"  {var:25s}  {ratio:6.1%}  {bar}")

    if report["outliers"]:
        print(f"\n--- 异常值变量 ---")
        for var, info in list(report["outliers"].items())[:10]:
            print(f"  {var:25s}  {info['n']} 条 ({info['ratio']:.1%})")

    if report["warnings"]:
        print(f"\n--- 警告 ({len(report['warnings'])}) ---")
        for w in report["warnings"]:
            print(f"  ⚠ {w}")

    print(f"{'='*60}\n")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("校验器模块已加载")
