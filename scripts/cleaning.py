import logging

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

MONEY_COLS = [
    "DisbursementGross",
    "BalanceGross",
    "ChgOffPrinGr",
    "GrAppv",
    "SBA_Appv",
]

SECTOR_MAP = {
    "11": "Agriculture",
    "21": "Mining",
    "22": "Utilities",
    "23": "Construction",
    "31": "Manufacturing",
    "32": "Manufacturing",
    "33": "Manufacturing",
    "42": "Wholesale",
    "44": "Retail",
    "45": "Retail",
    "48": "Transport",
    "49": "Transport",
    "51": "Information",
    "52": "Finance",
    "53": "RealEstate",
    "54": "Professional",
    "55": "Management",
    "56": "AdminSupport",
    "61": "Education",
    "62": "Healthcare",
    "71": "Arts",
    "72": "Hospitality",
    "81": "OtherServices",
    "92": "PublicAdmin",
}


def _fix_century(dt: pd.Series) -> pd.Series:
    # 61-68 pandas превращает в 2061-2068, хотя это кредиты 60-х годов
    years = np.where(dt.dt.year > 2026, dt.dt.year - 100, dt.dt.year)
    fixed = pd.to_datetime(
        {"year": years, "month": dt.dt.month, "day": dt.dt.day},
        errors="coerce",
    )
    return fixed


def _parse_money(df: pd.DataFrame) -> pd.DataFrame:
    for col in MONEY_COLS:
        df[f"{col}_num"] = pd.to_numeric(
            df[col]
            .astype(str)
            .str.replace(r"[\$,]", "", regex=True)
            .str.strip(),
            errors="coerce",
        )
    return df.drop(columns=MONEY_COLS)


def clean_sba_data(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    logger.info("Start cleaning: %d rows, %d cols", *df.shape)

    df = _parse_money(df)

    # в статусе погашенных кредитов пробелы: P I F
    df["MIS_Status"] = df["MIS_Status"].astype("string").str.replace(" ", "", regex=False)
    df = df.dropna(subset=["MIS_Status"])
    df = df[df["MIS_Status"].isin(["PIF", "CHGOFF"])].copy()
    df["target"] = (df["MIS_Status"] == "CHGOFF").astype("int8")
    df = df.drop(columns=["MIS_Status"])

    df = df.drop_duplicates(subset="LoanNr_ChkDgt")

    for col in ["RevLineCr", "LowDoc"]:
        # нули и буквы вроде T, C, A это старые пометки, выносим в Unknown
        df[col] = np.where(df[col].isin(["Y", "N"]), df[col], "Unknown")

    # 0 в NewExist это незаполненное поле
    bad_new_exist = df["NewExist"].isna() | (df["NewExist"] == 0)
    df.loc[bad_new_exist, "NewExist"] = np.nan
    df["NewExist"] = df["NewExist"].fillna(df["NewExist"].mode().iloc[0]).astype("int8")
    logger.info("Filled NewExist mode for %d rows", bad_new_exist.sum())

    df["is_franchise"] = (df["FranchiseCode"] > 1).astype("int8")
    df = df.drop(columns=["FranchiseCode"])

    for col in ["Name", "City", "State", "Bank", "BankState"]:
        df[col] = df[col].fillna("UNKNOWN")
    df["Zip"] = df["Zip"].astype(str).str.zfill(5)

    # нулевой код отрасли у 22% строк это неуказанная отрасль
    sector_code = df["NAICS"].astype(str).str.zfill(6).str[:2]
    df["naics_sector"] = sector_code.map(SECTOR_MAP).fillna("Unknown")

    app_dt = _fix_century(pd.to_datetime(df["ApprovalDate"], format="%d-%b-%y", errors="coerce"))
    dis_dt = _fix_century(pd.to_datetime(df["DisbursementDate"], format="%d-%b-%y", errors="coerce"))
    chg_dt = _fix_century(pd.to_datetime(df["ChgOffDate"], format="%d-%b-%y", errors="coerce"))

    df["ApprovalFY_num"] = pd.to_numeric(
        df["ApprovalFY"].astype(str).str.extract(r"(\d{4})")[0], errors="coerce"
    )
    df["FY_has_suffix"] = (
        df["ApprovalFY"].astype(str).str.contains(r"[A-Za-z]", na=False).astype("int8")
    )

    df["approval_year"] = app_dt.dt.year.astype("Int16")
    df["approval_quarter"] = app_dt.dt.quarter.astype("Int8")
    df["approval_month"] = app_dt.dt.month.astype("Int8")
    df["disburse_lag_days"] = (dis_dt - app_dt).dt.days

    df["ApprovalDate_dt"] = app_dt
    df["DisbursementDate_dt"] = dis_dt
    # пропуск в ChgOffDate у живых кредитов это норма, не заполняем
    df["ChgOffDate_dt"] = chg_dt

    bad_term = df["Term"] <= 0
    zero_disb = df["DisbursementGross_num"] <= 0
    df = df.loc[~(bad_term | zero_disb)].copy()
    logger.info(
        "Dropped invalid rows: term<=0 (%d), disbursement=0 (%d)",
        bad_term.sum(),
        zero_disb.sum(),
    )

    df["log_GrAppv"] = np.log1p(df["GrAppv_num"])
    df["log_NoEmp"] = np.log1p(df["NoEmp"])
    df["log_CreateJob"] = np.log1p(df["CreateJob"])
    df["log_RetainedJob"] = np.log1p(df["RetainedJob"])

    df["term_bucket"] = pd.cut(
        df["Term"],
        bins=[0, 60, 120, 240, 360, np.inf],
        labels=["up_to_5y", "5_10y", "10_20y", "20_30y", "over_30y"],
    ).astype(str)
    df["emp_bucket"] = pd.cut(
        df["NoEmp"],
        bins=[-1, 0, 10, 50, 200, 1000, np.inf],
        labels=["0", "1_10", "11_50", "51_200", "201_1000", "1000_plus"],
    ).astype(str)
    df["loan_size_bucket"] = pd.cut(
        df["GrAppv_num"],
        bins=[0, 25_000, 100_000, 350_000, 1_000_000, np.inf],
        labels=["micro", "small", "medium", "large", "xl"],
    ).astype(str)

    df["sba_guarantee_share"] = (df["SBA_Appv_num"] / df["GrAppv_num"]).round(4)

    df = df.drop(columns=["ApprovalDate", "ApprovalFY", "DisbursementDate", "ChgOffDate"])
    logger.info(
        "Cleaned dataset: %d rows, %d cols, default rate %.4f",
        len(df),
        df.shape[1],
        df["target"].mean(),
    )
    return df
