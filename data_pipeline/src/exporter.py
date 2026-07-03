"""
数据导出器

将合并后的数据集导出为 SQLite 数据库和 CSV 文件。
"""

import json
import logging
import sqlite3
from pathlib import Path
from typing import Optional

import pandas as pd

logger = logging.getLogger(__name__)


def export_all(
    wide_df: pd.DataFrame,
    quality_report: dict,
    output_dir: Optional[Path] = None,
):
    """
    导出最终数据集。

    Args:
        wide_df: 宽格式面板数据
        quality_report: 质量报告字典
        output_dir: 输出目录
    """
    if output_dir is None:
        output_dir = Path(__file__).parent.parent / "output"
    output_dir.mkdir(parents=True, exist_ok=True)

    # 1. 导出宽格式 CSV
    wide_path = output_dir / "data_wide.csv"
    wide_df.to_csv(wide_path, index=False)
    logger.info(f"宽格式 CSV 已导出: {wide_path} ({wide_df.shape})")

    # 2. 导出长格式 CSV
    id_vars = ["country_code", "country_name", "year"]
    value_vars = [c for c in wide_df.columns if c not in id_vars]
    long_df = wide_df.melt(
       id_vars=id_vars,
       value_vars=value_vars,
       var_name="variable_name",
       value_name="value",
    ).dropna(subset=["value"])

    long_path = output_dir / "data_long.csv"
    long_df.to_csv(long_path, index=False)
    logger.info(f"长格式 CSV 已导出: {long_path} ({long_df.shape})")

    # 3. 导出 SQLite 数据库
    db_path = output_dir / "data_merged.db"
    conn = sqlite3.connect(str(db_path))

    # 主数据表
    wide_df.to_sql("main", conn, if_exists="replace", index=False)
    logger.info(f"主表已写入 SQLite: {len(wide_df)} 行")

    # 质量报告表
    report_flat = _flatten_report(quality_report)
    report_df = pd.DataFrame(report_flat)
    report_df.to_sql("quality_report", conn, if_exists="replace", index=False)

    # 数据字典表
    data_dict = _build_data_dictionary(wide_df)
    data_dict.to_sql("data_dictionary", conn, if_exists="replace", index=False)

    # 元数据表
    metadata = pd.DataFrame(
        [
            {"key": "n_countries", "value": int(wide_df["country_code"].nunique())},
            {"key": "n_years", "value": int(wide_df["year"].nunique())},
            {"key": "n_variables", "value": len(value_vars)},
            {"key": "year_min", "value": int(wide_df["year"].min())},
            {"key": "year_max", "value": int(wide_df["year"].max())},
            {"key": "n_rows", "value": len(wide_df)},
            {"key": "export_time", "value": pd.Timestamp.now().isoformat()},
        ]
    )
    metadata.to_sql("metadata", conn, if_exists="replace", index=False)

    conn.close()
    logger.info(f"SQLite 数据库已创建: {db_path}")

    # 4. 导出数据字典 CSV
    dict_path = output_dir / "data_dictionary.csv"
    data_dict.to_csv(dict_path, index=False)
    logger.info(f"数据字典已导出: {dict_path}")

    # 5. 导出质量报告 JSON
    report_path = output_dir / "quality_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(quality_report, f, ensure_ascii=False, indent=2)
    logger.info(f"质量报告已导出: {report_path}")

    return {
        "wide_csv": str(wide_path),
        "long_csv": str(long_path),
        "sqlite_db": str(db_path),
        "data_dict": str(dict_path),
        "quality_report": str(report_path),
    }


def _flatten_report(report: dict) -> list[dict]:
    """将质量报告展平为表格格式"""
    rows = []
    for var, ratio in report.get("variable_missing", {}).items():
        row = {"variable": var, "metric": "missing_ratio", "value": ratio}
        rows.append(row)
    for var, info in report.get("outliers", {}).items():
        rows.append({"variable": var, "metric": "outlier_count", "value": info["n"]})
        rows.append({"variable": var, "metric": "outlier_ratio", "value": info["ratio"]})
    for var, info in report.get("range_issues", {}).items():
        rows.append({"variable": var, "metric": "range_issues", "value": info["n"]})
    return rows


def _build_data_dictionary(df: pd.DataFrame) -> pd.DataFrame:
    """从数据框生成数据字典"""
    rows = []
    for col in df.columns:
        if col in ("country_code", "country_name", "year"):
            dtype = "identifier"
        else:
            dtype = str(df[col].dtype)
        n_non_null = df[col].notna().sum()
        n_total = len(df)
        missing_ratio = 1 - n_non_null / n_total if n_total > 0 else 1
        rows.append(
            {
                "variable": col,
                "dtype": dtype,
                "n_non_null": n_non_null,
                "missing_ratio": round(missing_ratio, 4),
                "n_unique": int(df[col].nunique()) if col not in ("country_code", "country_name", "year") else "",
            }
        )
    return pd.DataFrame(rows)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("导出器模块已加载")
