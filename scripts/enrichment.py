"""Исторические показатели для SBA. Загрузка не требует ключей API."""

import logging
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZipFile

import pandas as pd

logger = logging.getLogger(__name__)
CACHE = Path(__file__).resolve().parents[1] / "data" / "external"
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id="
BEA = "https://apps.bea.gov/regional/zip/SAINC.zip"

# Первые две цифры GeoFIPS переводим в код штата из SBA. Например, 06000 → CA.
FIPS = {
    "01": "AL", "02": "AK", "04": "AZ", "05": "AR", "06": "CA", "08": "CO",
    "09": "CT", "10": "DE", "11": "DC", "12": "FL", "13": "GA", "15": "HI",
    "16": "ID", "17": "IL", "18": "IN", "19": "IA", "20": "KS", "21": "KY",
    "22": "LA", "23": "ME", "24": "MD", "25": "MA", "26": "MI", "27": "MN",
    "28": "MS", "29": "MO", "30": "MT", "31": "NE", "32": "NV", "33": "NH",
    "34": "NJ", "35": "NM", "36": "NY", "37": "NC", "38": "ND", "39": "OH",
    "40": "OK", "41": "OR", "42": "PA", "44": "RI", "45": "SC", "46": "SD",
    "47": "TN", "48": "TX", "49": "UT", "50": "VT", "51": "VA", "53": "WA",
    "54": "WV", "55": "WI", "56": "WY",
}


def _read_source(filename, url, refresh):
    """Читаем локальную копию или скачиваем файл для последующей проверки."""
    path = CACHE / filename
    if path.is_file() and not refresh:
        logger.info("Используем локальную копию %s", path)
        return path

    logger.info("Загрузка %s", url)
    request = Request(url, headers={"User-Agent": "SBA-loan-project/1.0"})
    with urlopen(request, timeout=90) as response:
        return BytesIO(response.read())


def _cache_download(filename, source):
    """В кэш попадают только успешно прочитанные файлы."""
    if isinstance(source, BytesIO):
        CACHE.mkdir(parents=True, exist_ok=True)
        path = CACHE / filename
        tmp = path.with_suffix(path.suffix + ".part")
        tmp.write_bytes(source.getvalue())
        tmp.replace(path)


def _read_fred(filename, series, refresh):
    source = _read_source(filename, FRED + ",".join(series), refresh)
    df = pd.read_csv(source, na_values=["."])
    if df.empty or set(df.columns) != {"observation_date", *series}:
        raise ValueError(f"Неполный набор рядов FRED в {filename}")

    df["month"] = pd.to_datetime(df.pop("observation_date")).dt.strftime("%Y-%m")
    df[series] = df[series].apply(pd.to_numeric)
    if df["month"].isna().any() or df["month"].duplicated().any() or df[series].isna().all().any():
        raise ValueError(f"Некорректный месяц или пустой ряд в {filename}")
    _cache_download(filename, source)
    return df


def load_unemployment(refresh=False):
    """BLS — ежемесячная безработица по штатам, %."""
    states = list(FIPS.values())
    groups = []
    # FRED отдаёт до 12 рядов за запрос, а нам нужен 51 (50 штатов и округ Колумбия).
    for i in range(0, len(states), 12):
        batch = states[i:i + 12]
        codes = [state + "UR" for state in batch]
        data = _read_fred(f"bls-{batch[0]}.csv", codes, refresh)

        # После melt каждая строка соответствует штату и месяцу. Из CAUR получаем CA.
        table = data.melt(id_vars="month", var_name="State", value_name="state_unemployment_pct")
        table["State"] = table["State"].str[:-2]
        groups.append(table)

    df = pd.concat(groups).sort_values("month", kind="stable", ignore_index=True)
    if not df["state_unemployment_pct"].dropna().between(0, 100).all():
        raise ValueError("Уровень безработицы за пределами 0–100%")
    return df


def load_income(refresh=False):
    """BEA — годовой доход на душу населения по штатам, доллары США."""
    source = _read_source("SAINC.zip", BEA, refresh)
    with ZipFile(source) as archive:
        name, = [s for s in archive.namelist() if s.startswith("SAINC1__ALL_AREAS_")
                 and s.endswith(".csv")]
        with archive.open(name) as file:
            data = pd.read_csv(file, dtype=str, skipinitialspace=True, encoding="latin1", na_values=["(NA)"])

    # В SAINC1 код 3 означает доход на душу населения. Фильтр по State исключает
    # сводные строки по регионам и стране.
    data["State"] = data["GeoFIPS"].map({code + "000": state for code, state in FIPS.items()})
    rows = data.loc[(data["LineCode"] == "3") & (data["Unit"] == "Dollars") & data["State"].notna()]
    if len(rows) != len(FIPS) or set(rows["State"]) != set(FIPS.values()):
        raise ValueError("В SAINC1 ожидается по одному ряду дохода на каждый штат и DC")

    years = [col for col in rows.columns if col.isdigit() and len(col) == 4]
    df = rows.melt(id_vars=["GeoFIPS", "State"], value_vars=years, var_name="year", value_name="state_pcpi_usd")
    df["year"] = df["year"].astype(int)
    df["state_pcpi_usd"] = pd.to_numeric(df["state_pcpi_usd"])
    if df["state_pcpi_usd"].isna().all() or (df["state_pcpi_usd"] <= 0).any():
        raise ValueError("Некорректные значения дохода BEA")
    _cache_download("SAINC.zip", source)
    return df.sort_values(["GeoFIPS", "year"], ignore_index=True).drop(columns="GeoFIPS")


def load_fed_rate(refresh=False):
    """ФРС — среднемесячная эффективная ставка по федеральным фондам, %."""
    df = _read_fred("fedfunds.csv", ["FEDFUNDS"], refresh)
    return df[["month", "FEDFUNDS"]].rename(columns={"FEDFUNDS": "fed_funds_pct"})


# Статистику публикуют с задержкой. Для кредита, одобренного в январе 2007 года,
# берём безработицу за ноябрь 2006 года, доход за 2005 год и ставку за декабрь 2006 года.

def merge_unemployment(df, unemployment):
    """Безработица в штате за два месяца до одобрения."""
    keys = pd.DataFrame({
        "State": df["State"].str.strip().str.upper(),
        "month": (df["ApprovalDate_dt"].dt.to_period("M") - 2).astype(str),
    })
    # left сохраняет кредиты без совпадений, а many_to_one не даёт дублям
    # в статистике увеличить число строк при объединении.
    merged = pd.merge(keys, unemployment, on=["State", "month"], how="left", validate="many_to_one")

    # После левого объединения порядок кредитов сохраняется, но индекс может измениться.
    df["state_unemployment_pct"] = merged["state_unemployment_pct"].to_numpy()
    return df


def merge_income(df, income):
    """Доход в штате за два календарных года до одобрения."""
    keys = pd.DataFrame({
        "State": df["State"].str.strip().str.upper(),
        "year": df["ApprovalDate_dt"].dt.year - 2,
    })
    merged = pd.merge(keys, income, on=["State", "year"], how="left", validate="many_to_one")
    df["state_pcpi_usd"] = merged["state_pcpi_usd"].to_numpy()
    return df


def merge_fed_rate(df, fed_rate):
    """Единая для всех штатов ставка за предыдущий месяц."""
    month = df["ApprovalDate_dt"].dt.to_period("M") - 1
    keys = pd.DataFrame({"month": month.astype(str)})
    merged = pd.merge(keys, fed_rate, on="month", how="left", validate="many_to_one")
    df["fed_funds_pct"] = merged["fed_funds_pct"].to_numpy()
    return df


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    load_unemployment(refresh=True)
    load_income(refresh=True)
    load_fed_rate(refresh=True)
