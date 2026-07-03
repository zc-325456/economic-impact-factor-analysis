#!/usr/bin/env python3
"""
经济影响因素数据采集管道 — 主入口

一键运行: python run_pipeline.py
"""

import logging
import sys
import time
from pathlib import Path

# 确保 src 在 Python 路径中
sys.path.insert(0, str(Path(__file__).parent))

from src import (
    world_bank,
    penn_world_table,
    un_population,
    fraser_institute,
    imf_data,
    merger,
    validator,
    exporter,
)


def setup_logging(verbose: bool = False):
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
        handlers=[logging.StreamHandler()],
    )


def run_pipeline(output_dir: Path, verbose: bool = False) -> dict:
    """
    运行完整数据采集管道。

    Args:
        output_dir: 输出目录
        verbose: 是否输出调试日志

    Returns:
        管道执行结果汇总
    """
    logger = logging.getLogger("pipeline")
    start_time = time.time()
    results = {}

    logger.info("=" * 60)
    logger.info("经济影响因素数据采集管道 — 启动")
    logger.info("=" * 60)

    # ---------- 阶段 1: 各数据源采集 ----------
    logger.info("\n[阶段 1/4] 数据采集\n")

    source_dfs = {}

    # 1a. World Bank WDI
    logger.info("--- 采集 World Bank WDI ---")
    try:
        df_wdi = world_bank.fetch_wdi()
        source_dfs["world_bank"] = df_wdi
        results["wdi"] = len(df_wdi)
        logger.info(f"  → {len(df_wdi)} 条记录")
    except Exception as e:
        logger.error(f"  WDI 采集失败: {e}")
        results["wdi"] = f"ERROR: {e}"

    # 1b. WGI
    logger.info("--- 采集 WGI (治理指标) ---")
    try:
        df_wgi = world_bank.fetch_wgi()
        source_dfs["wgi"] = df_wgi
        results["wgi"] = len(df_wgi)
        logger.info(f"  → {len(df_wgi)} 条记录")
    except Exception as e:
        logger.error(f"  WGI 采集失败: {e}")
        results["wgi"] = f"ERROR: {e}"

    # 1c. Penn World Table
    logger.info("--- 采集 Penn World Table ---")
    try:
        df_pwt = penn_world_table.fetch(output_dir=output_dir / "raw")
        source_dfs["penn_world_table"] = df_pwt
        results["pwt"] = len(df_pwt)
        logger.info(f"  → {len(df_pwt)} 条记录")
    except Exception as e:
        logger.error(f"  PWT 采集失败: {e}")
        results["pwt"] = f"ERROR: {e}"

    # 1d. UN Population
    logger.info("--- 采集 UN Population ---")
    try:
        df_un = un_population.fetch(output_dir=output_dir / "raw")
        source_dfs["un_population"] = df_un
        results["un_population"] = len(df_un)
        logger.info(f"  → {len(df_un)} 条记录")
    except Exception as e:
        logger.error(f"  UN 采集失败: {e}")
        results["un_population"] = f"ERROR: {e}"

    # 1e. Fraser Institute
    logger.info("--- 采集 Fraser Institute ---")
    try:
        df_fraser = fraser_institute.fetch(output_dir=output_dir / "raw")
        source_dfs["fraser_institute"] = df_fraser
        results["fraser"] = len(df_fraser)
        logger.info(f"  → {len(df_fraser)} 条记录")
    except Exception as e:
        logger.error(f"  Fraser 采集失败: {e}")
        results["fraser"] = f"ERROR: {e}"

    # 1f. IMF
    logger.info("--- 采集 IMF ---")
    try:
        df_imf = imf_data.fetch(output_dir=output_dir / "raw")
        source_dfs["imf"] = df_imf
        results["imf"] = len(df_imf)
        logger.info(f"  → {len(df_imf)} 条记录")
    except Exception as e:
        logger.error(f"  IMF 采集失败: {e}")
        results["imf"] = f"ERROR: {e}"

    # ---------- 阶段 2: 数据合并 ----------
    logger.info(f"\n[阶段 2/4] 数据合并\n")

    try:
        merged_df = merger.merge_sources(source_dfs)
        results["merged_shape"] = list(merged_df.shape) if not merged_df.empty else [0, 0]
        logger.info(f"  → 合并后: {merged_df.shape}")
    except Exception as e:
        logger.error(f"  合并失败: {e}")
        results["merge_error"] = str(e)
        logger.error("管道中止")
        return results

    # ---------- 阶段 3: 数据质量校验 ----------
    logger.info(f"\n[阶段 3/4] 数据质量校验\n")

    try:
        quality_report = validator.validate(merged_df)
        results["quality_report"] = {
            "n_warnings": len(quality_report.get("warnings", [])),
            "n_vars_with_outliers": len(quality_report.get("outliers", {})),
        }
        validator.print_report(quality_report)
    except Exception as e:
        logger.error(f"  校验失败: {e}")
        quality_report = {"warnings": [f"校验异常: {e}"]}
        results["quality_error"] = str(e)

    # ---------- 阶段 4: 导出 ----------
    logger.info(f"\n[阶段 4/4] 数据导出\n")

    try:
        export_paths = exporter.export_all(merged_df, quality_report, output_dir=output_dir)
        results["export_paths"] = export_paths
        for name, path in export_paths.items():
            logger.info(f"  {name}: {path}")
    except Exception as e:
        logger.error(f"  导出失败: {e}")
        results["export_error"] = str(e)

    # ---------- 总结 ----------
    elapsed = time.time() - start_time
    logger.info("=" * 60)
    logger.info(f"管道执行完成! 耗时: {elapsed:.1f} 秒")
    logger.info("=" * 60)

    results["elapsed_seconds"] = round(elapsed, 1)
    return results


def main():
    import argparse

    parser = argparse.ArgumentParser(description="经济影响因素数据采集管道")
    parser.add_argument("-v", "--verbose", action="store_true", help="输出调试日志")
    parser.add_argument("-o", "--output", type=str, default=None, help="输出目录")
    args = parser.parse_args()

    setup_logging(verbose=args.verbose)

    output_dir = Path(args.output) if args.output else (Path(__file__).parent / "output")
    output_dir.mkdir(parents=True, exist_ok=True)

    results = run_pipeline(output_dir, verbose=args.verbose)

    # 最终摘要
    print(f"\n{'='*60}")
    print(f"最终摘要")
    print(f"{'='*60}")
    for key, val in results.items():
        if key == "export_paths":
            continue
        print(f"  {key}: {val}")

    if "export_paths" in results:
        print(f"\n  产出文件:")
        for name, path in results["export_paths"].items():
            print(f"    {name}: {path}")


if __name__ == "__main__":
    main()
