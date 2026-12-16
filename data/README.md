# Данные

Скачайте датасет [SBAnational.csv](https://www.kaggle.com/datasets/mirbektoktogaraev/should-this-loan-be-approved-or-denied) с Kaggle и положите сюда:

```text
loan_project/data/SBAnational.csv
```

CSV-файлы и Parquet не коммитятся в Git (файл весит больше 100 МБ — лимита GitHub). Docker монтирует эту папку в контейнер Airflow как `/opt/airflow/data`.
