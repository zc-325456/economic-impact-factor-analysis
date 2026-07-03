"""
World Bank WDI + WGI 数据采集模块

通过 World Bank REST API v2 直接采集。
"""

import logging
import time
from pathlib import Path
from typing import Optional

import pandas as pd
import requests
import yaml

logger = logging.getLogger(__name__)

# World Bank API 返回的区域汇总代码，需要排除
REGION_CODES = {
    "AFE", "AFW", "ARB", "CEB", "CSS", "EAP", "EAR", "EAS",
    "ECA", "ECS", "EUU", "HIC", "HPC", "IBT", "ICR", "IDA",
    "IDB", "IDX", "LAC", "LCN", "LDC", "LIC", "LMC", "LMY",
    "LTN", "MEA", "MIC", "MNA", "NAC", "NOC", "OED", "PRE",
    "PST", "SAS", "SSA", "SSF", "SST", "TEA", "TEC", "TLA",
    "TMN", "TSA", "TSS", "UMC", "WLD", "EAS", "ECS", "LCN",
    "MEA", "NAC", "SAS", "SSF", "ZH", "Z4", "Z7", "ZQ", "ZT",
    "XK", "1A", "1W", "EU", "HK",
}


def load_config() -> dict:
    config_path = Path(__file__).parent.parent / "config" / "sources.yaml"
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def _fetch_world_bank_api(indicator_code: str, var_name: str) -> list[dict]:
    """采集单个指标的全部年份数据"""
    records = []
    url = (
        f"https://api.worldbank.org/v2/country/all/indicator/{indicator_code}"
        f"?format=json&per_page=50000"
    )
    try:
        resp = requests.get(url, timeout=120)
        resp.raise_for_status()
        data = resp.json()

        if not isinstance(data, list) or len(data) < 2 or data[1] is None:
            logger.warning(f"指标 {indicator_code}: 无数据返回")
            return records

        for item in data[1]:
            if item.get("value") is None:
                continue
            iso3 = item.get("countryiso3code", "")
            if not iso3 or iso3 in REGION_CODES:
                continue
            try:
                year = int(item["date"])
            except (ValueError, TypeError):
                continue
            records.append({
                "country_code": iso3,
                "country_name": item.get("country", {}).get("value", ""),
                "year": year,
                "variable_name": var_name,
                "value": float(item["value"]),
                "source": "WDI",
            })

    except requests.RequestException as e:
        logger.error(f"World Bank API 请求失败 ({indicator_code}): {e}")
    except (ValueError, TypeError, KeyError) as e:
        logger.error(f"World Bank API 解析失败 ({indicator_code}): {e}")

    logger.info(f"  {indicator_code} ({var_name}): {len(records)} 条记录")
    return records


def fetch_wdi(config: Optional[dict] = None) -> pd.DataFrame:
    """从 World Bank API 采集所有 WDI 指标"""
    if config is None:
        config = load_config()

    wb_config = config["world_bank"]
    variables = wb_config["variables"]
    year_start = config["year_start"]
    year_end = config["year_end"]

    all_records = []
    for i, (indicator_code, var_name) in enumerate(variables.items()):
        records = _fetch_world_bank_api(indicator_code, var_name)
        all_records.extend(records)
        if (i + 1) % 5 == 0:
            logger.info(f" 进度: {i+1}/{len(variables)} 个指标")

    if not all_records:
        logger.warning("WDI 数据未采集到任何记录")
        return pd.DataFrame(columns=["country_code", "country_name", "year", "variable_name", "value", "source"])

    result = pd.DataFrame(all_records)
    # 筛选年份范围
    result = result[(result["year"] >= year_start) & (result["year"] <= year_end)].copy()
    logger.info(f"WDI 采集完成: {len(result)} 条记录, {result['variable_name'].nunique()} 个变量, {result['country_code'].nunique()} 个国家")
    return result[["country_code", "country_name", "year", "variable_name", "value", "source"]]


def fetch_wgi(config: Optional[dict] = None) -> pd.DataFrame:
    """采集 Worldwide Governance Indicators"""
    if config is None:
        config = load_config()

    wgi_config = config["wgi"]
    variables = wgi_config["variables"]
    year_start = config["year_start"]
    year_end = config["year_end"]

    all_records = []
    for indicator_code, var_name in variables.items():
        records = _fetch_world_bank_api(indicator_code, var_name)
        all_records.extend(records)

    if not all_records:
        logger.warning("WGI 数据未采集到任何记录")
        return pd.DataFrame(columns=["country_code", "country_name", "year", "variable_name", "value", "source"])

    result = pd.DataFrame(all_records)
    result["source"] = "WGI"
    result = result[(result["year"] >= year_start) & (result["year"] <= year_end)].copy()
    logger.info(f"WGI 采集完成: {len(result)} 条记录, {result['variable_name'].nunique()} 个变量")
    return result[["country_code", "country_name", "year", "variable_name", "value", "source"]]


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    df = fetch_wdi()
    print(f"WDI 采集完成: {len(df)} 条记录")
    print(f"变量: {df['variable_name'].unique()}")
    print(df.head())
