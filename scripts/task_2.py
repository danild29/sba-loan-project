import pandas as pd

from common import get_logger
from task_1 import load_parquet, save_parquet

logger = get_logger("task_2")


def run() -> None:
    df = load_parquet("task_1/raw.parquet")
    logger.info("Loaded task_1/raw.parquet: %s rows", len(df))

    # TODO: collect at least 3 external sources (e.g. US unemployment, GDP,
    # state statistics, NAICS reference) and merge them with df here.
    enriched_df = df.copy()

    save_parquet(enriched_df, "task_2/enriched.parquet")
    logger.info("Saved task_2/enriched.parquet to MinIO")


if __name__ == "__main__":
    run()
