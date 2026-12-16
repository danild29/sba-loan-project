from datetime import datetime

from airflow import DAG
from airflow.operators.bash import BashOperator

default_args = {
    "owner": "airflow",
    "retries": 0,
}

with DAG(
    dag_id="sba_loan_pipeline",
    default_args=default_args,
    start_date=datetime(2024, 1, 1),
    schedule_interval=None,
    catchup=False,
    tags=["sba", "minio"],
) as dag:
    task_1 = BashOperator(
        task_id="task_1",
        bash_command="python /opt/airflow/scripts/task_1.py",
    )

    task_2 = BashOperator(
        task_id="task_2",
        bash_command="python /opt/airflow/scripts/task_2.py",
    )

    task_3 = BashOperator(
        task_id="task_3",
        bash_command="python /opt/airflow/scripts/task_3.py",
    )

    task_1 >> task_2 >> task_3
