from common import get_logger
from task_1 import load_parquet, save_parquet

logger = get_logger("task_3")


def run() -> None:
    df = load_parquet("task_2/enriched.parquet")
    logger.info("Loaded task_2/enriched.parquet: %s rows", len(df))

    # TODO: handle missing values, outliers, encode categories,
    # create buckets and date/amount features here.
    clean_df = df.copy()

    save_parquet(clean_df, "task_3/clean.parquet")
    logger.info("Saved task_3/clean.parquet to MinIO")


if __name__ == "__main__":
    run()
