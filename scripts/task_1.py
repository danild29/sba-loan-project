from io import BytesIO

import pandas as pd

from common import get_bucket, get_logger, get_s3_client

logger = get_logger("task_1")


def save_parquet(df: pd.DataFrame, key: str) -> None:
    buffer = BytesIO()
    df.to_parquet(buffer, engine="pyarrow", index=False)
    buffer.seek(0)
    get_s3_client().put_object(Bucket=get_bucket(), Key=key, Body=buffer.getvalue())


def load_parquet(key: str) -> pd.DataFrame:
    obj = get_s3_client().get_object(Bucket=get_bucket(), Key=key)
    return pd.read_parquet(BytesIO(obj["Body"].read()), engine="pyarrow")


def run() -> None:
    raw_path = "/opt/airflow/data/SBAnational.csv"
    logger.info("Reading raw dataset from %s", raw_path)
    # в ApprovalFY есть метки вроде 1976A, без строкового типа pyarrow падает
    df = pd.read_csv(
        raw_path,
        encoding="utf-8-sig",
        dtype={"ApprovalFY": "string"},
        low_memory=False,
    )
    logger.info("Loaded raw dataset: %s rows, %s columns", *df.shape)
    save_parquet(df, "task_1/raw.parquet")
    logger.info("Saved task_1/raw.parquet to MinIO")


if __name__ == "__main__":
    run()
