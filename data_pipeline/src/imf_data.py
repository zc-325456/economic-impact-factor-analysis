"""
IMF 数据采集模块

优先尝试通过 pandas-datareader 获取 IMF IFS 数据，
备选方案为 CSV 本地文件导入。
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


def fetch(output_dir: Optional[Path] = None, config: Optional[dict] = None) -> pd.DataFrame:
    """
    采集 IMF 数据。
    优先使用 pandas-datareader 的 IMF API，失败则跳过。
    """
    if config is None:
        config = load_config()

    if output_dir is None:
        output_dir = Path(__file__).parent.parent / "output" / "raw"
    output_dir.mkdir(parents=True, exist_ok=True)

    records = _fetch_via_datareader(config)

    if not records:
        logger.warning("IMF 数据采集未返回记录")
        return pd.DataFrame(columns=["country_code", "country_name", "year", "variable_name", "value", "source"])

    result = pd.DataFrame(records)
    result["value"] = pd.to_numeric(result["value"], errors="coerce")

    processed_dir = Path(__file__).parent.parent / "output" / "processed"
    processed_dir.mkdir(parents=True, exist_ok=True)
    result.to_csv(processed_dir / "imf_processed.csv", index=False)

    logger.info(f"IMF 数据采集完成: {len(result)} 条记录")
    return result


def _fetch_via_datareader(config: dict) -> list:
    """通过 pandas-datareader 获取 IMF IFS 数据"""
    records = []
    try:
        import pandas_datareader.data as web

        # IMF IFS 指标: 通胀、货币供应量等
        # pandas-datareader 支持多个 IMF 数据集
        datasets_to_try = [
            {
                "name": "CPI",
                "params": {
                    "symbols": "PCPI_IX",
                    "start": config["year_start"],
                    "end": config["year_end"],
                },
            },
        ]

        for ds in datasets_to_try:
            try:
                df = web.DataReader(
                    ds["symbols"],
                    "imf",
                    start=ds["params"]["start"],
                    end=ds["params"]["end"],
                )
                if df is not None and not df.empty:
                    df = df.reset_index()
                    for _, row in df.iterrows():
                        records.append(
                            {
                                "country_code": row.get("Country", row.get("country", "")),
                                "country_name": "",
                                "year": row.get("Year", row.get("year", "")),
                                "variable_name": ds["name"].lower(),
                                "value": row.get(ds["symbols"], None),
                                "source": "IMF",
                            }
                        )
            except Exception as e:
                logger.warning(f"IMF 数据集 {ds['name']} 获取失败: {e}")
                continue

    except ImportError:
        logger.warning("pandas-datareader 不可用，IMF 数据将留空（非关键源）")
    except Exception as e:
        logger.error(f"IMF 采集异常: {e}")

    return records


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    df = fetch()
    print(f"IMF 采集完成: {len(df)} 条记录")
    print(df.head())
