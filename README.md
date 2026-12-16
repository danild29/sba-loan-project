# SBA Loan Default Project

## Структура

- `dags/` — DAG-и Airflow (оркестрация задач).
- `scripts/` — Python-скрипты задач (`task_1.py`, `task_2.py`, `task_3.py`) и общие утилиты (`common.py`).
- `notebooks/` — ноутбуки для разведывательного анализа (EDA) и прототипирования.
- `data/` — локальная папка для сырых файлов (`SBAnational.csv`), смонтированная в контейнер как `/opt/airflow/data` (в Git не попадает).
- `docker-compose.yml`, `Dockerfile` — окружение Airflow + Postgres + MinIO S3.

## Запуск

1. Скопировать `.env.example` в `.env` (или создать `.env` с теми же переменными).
2. Положить `SBAnational.csv` в папку `data/`.
3. Поднять окружение:

```bash
docker compose up -d --build
```

- Airflow UI: http://localhost:8081 (`admin` / `admin`), DAG `sba_loan_pipeline` (порт 8080 на машине был занят, поэтому проброшен 8081).
- MinIO Console: http://localhost:9001 (`minioadmin` / `minioadmin`), бакет `pipeline`.

После изменения кода в `scripts/` или `dags/` перезапуск контейнеров не обязателен (папки смонтированы как volumes), но можно выполнить:

```bash
docker compose restart airflow-scheduler airflow-webserver
```

## Тест запуска отдельной задачи без Airflow

```bash
docker compose exec airflow-webserver python /opt/airflow/scripts/task_1.py
```
