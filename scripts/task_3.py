from botocore.exceptions import ClientError

from cleaning import clean_sba_data
from common import get_bucket, get_logger, get_s3_client
from task_1 import load_parquet, save_parquet

logger = get_logger("task_3")


def run() -> None:
    s3 = get_s3_client()
    try:
        s3.head_object(Bucket=get_bucket(), Key="task_2/enriched.parquet")
        source_key = "task_2/enriched.parquet"
    except ClientError:
        # пока обогащение не собрано, берём сырые данные из первой задачи
        source_key = "task_1/raw.parquet"

    df = load_parquet(source_key)
    logger.info("Loaded %s: %d rows", source_key, len(df))

    clean_df = clean_sba_data(df)
    save_parquet(clean_df, "task_3/clean.parquet")
    logger.info("Saved task_3/clean.parquet to MinIO")


if __name__ == "__main__":
    run()
