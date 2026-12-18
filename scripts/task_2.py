from zipfile import ZipFile

import pandas as pd

from common import get_logger
from enrichment import (
    BEA,
    _read_fred,
    _read_source,
    load_fed_rate,
    load_income,
    load_unemployment,
    merge_fed_rate,
    merge_income,
    merge_unemployment,
)
from task_1 import load_parquet, save_parquet

logger = get_logger("task_2")
SEPARATOR = "-----------------------------------------------------------"


def log_dataset(name, df):
    logger.info(SEPARATOR)
    logger.info("%s | %d строк, %d столбцов", name, *df.shape)
    logger.info("df.head(5)\n%s", df.head(5).to_string(index=False, line_width=120))
    logger.info("df.describe()\n%s", df.describe().to_string(line_width=120))
    logger.info("df.isnull().sum()\n%s", df.isnull().sum().to_string())
    logger.info(SEPARATOR)


def fill_missing_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Заполняет пропуски в показателях штата данными по США за тот же период.

    Флаг *_is_estimated равен 1 только там, где подставлено значение по стране.
    Если для нужного периода нет данных и по США, оставляем пропуск.
    """
    df = df.copy()
    missing_unemployment = df["state_unemployment_pct"].isna()
    missing_income = df["state_pcpi_usd"].isna()

    # Если штат неизвестен или месяц раньше января 1976 года, берём безработицу по США.
    if missing_unemployment.any():
        rates = _read_fred("unrate.csv", ["UNRATE"], refresh=False)
        log_dataset("BLS — безработица по США, %", rates)

        months = df.loc[missing_unemployment, "ApprovalDate_dt"].dt.to_period("M") - 2
        values = months.astype(str).map(rates.set_index("month")["UNRATE"])
        df.loc[missing_unemployment, "state_unemployment_pct"] = values

    # Берём доход по США из строки GeoFIPS 00000. Простое среднее по штатам
    # не учитывало бы разницу в численности населения.
    if missing_income.any():
        source = _read_source("SAINC.zip", BEA, refresh=False)
        with ZipFile(source) as archive:
            name, = [s for s in archive.namelist() if s.startswith("SAINC1__ALL_AREAS_")
                     and s.endswith(".csv")]
            with archive.open(name) as file:
                data = pd.read_csv(file, dtype=str, skipinitialspace=True,
                                   encoding="latin1", na_values=["(NA)"])
        usa = data.loc[
            (data["GeoFIPS"] == "00000") & (data["LineCode"] == "3") & (data["Unit"] == "Dollars")
        ]
        if len(usa) != 1:
            raise ValueError("В SAINC1 ожидается одна строка дохода на душу населения США")

        income_by_year = pd.to_numeric(usa.filter(regex=r"^\d{4}$").iloc[0])
        income_by_year.index = income_by_year.index.astype(int)
        log_dataset("BEA — доход на душу населения США, USD",
                    income_by_year.rename_axis("year").reset_index(name="us_pcpi_usd"))
        years = df.loc[missing_income, "ApprovalDate_dt"].dt.year - 2
        df.loc[missing_income, "state_pcpi_usd"] = years.map(income_by_year)

    logger.info("Заполнение пропусков общенациональными показателями")
    for column, missing, flag in [
        ("state_unemployment_pct", missing_unemployment, "unemployment_is_estimated"),
        ("state_pcpi_usd", missing_income, "income_is_estimated"),
    ]:
        filled = missing & df[column].notna()
        if flag in df:
            # При повторном вызове сохраняем отметки о прошлых подстановках.
            filled_before = df[flag].eq(1) & ~missing
            df[flag] = (filled_before | filled).astype("int8")
        else:
            df[flag] = filled.astype("int8")
        logger.info("%s | пропусков было %d, заполнено по США %d, осталось %d",
                    column, missing.sum(), filled.sum(), df[column].isna().sum())
    return df


def run() -> None:
    df = load_parquet("task_1/raw.parquet")
    log_dataset("SBA — кредиты", df)

    unemployment = load_unemployment()
    log_dataset("BLS — безработица по штатам, %", unemployment)

    income = load_income()
    log_dataset("BEA — доход на душу населения по штатам, USD", income)

    fed_rate = load_fed_rate()
    log_dataset("ФРС — эффективная ставка по федеральным фондам, %", fed_rate)

    unemployment = unemployment.dropna(subset=["state_unemployment_pct"])
    income = income.dropna(subset=["state_pcpi_usd"])

    df = merge_unemployment(df, unemployment)
    df = merge_income(df, income)
    df = merge_fed_rate(df, fed_rate)

    # Считаем совпадения до подстановок, чтобы видеть реальное покрытие по штатам.
    for column in ["state_unemployment_pct", "state_pcpi_usd", "fed_funds_pct"]:
        matches = df[column].notna().sum()
        if not matches:
            raise ValueError(f"Нет совпадений для {column}")
        logger.info("%s: %d из %d (%.3f%%)", column, matches, len(df), 100 * matches / len(df))

    df = fill_missing_indicators(df)

    save_parquet(unemployment, "task_2/sources/state_unemployment_pct.parquet")
    save_parquet(income, "task_2/sources/state_pcpi_usd.parquet")
    save_parquet(fed_rate, "task_2/sources/fed_funds_pct.parquet")
    save_parquet(df, "task_2/enriched.parquet")
    logger.info("Сохранён task_2/enriched.parquet: %d строк, %d столбцов", *df.shape)


if __name__ == "__main__":
    run()
