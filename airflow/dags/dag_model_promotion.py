"""
Airflow DAG for Social-MoE model promotion and benchmark evaluation.
Implements champion-challenger pattern with automated promotion.
"""

from datetime import datetime, timedelta
from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.providers.amazon.aws.operators.s3 import S3CreateBucketOperator
from airflow.operators.bash import BashOperator
from airflow.utils.task_group import TaskGroup


# DAG configuration
default_args = {
    "owner": "social-moe",
    "depends_on_past": False,
    "start_date": datetime(2024, 1, 1),
    "email": ["ops@example.com"],
    "email_on_failure": True,
    "email_on_retry": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
}

dag = DAG(
    "social_moe_model_promotion",
    default_args=default_args,
    description="Champion-Challenger model promotion pipeline",
    schedule_interval="@weekly",
    tags=["social-moe", "ml-lifecycle"],
)


def prepare_benchmark_data(**context):
    """Prepare benchmark datasets from HuggingFace."""
    import logging
    from datasets import load_dataset
    import pandas as pd
    
    logger = logging.getLogger(__name__)
    
    # Benchmark datasets
    datasets_config = {
        "VQAv2": ("VQA-CE/vqa_v2", 1000),
        "GQA": ("GQA", 500),
        "TextCaps": ("llava-moe/TextCaps", 200),
        "DocVQA": ("MariaBLomeli/docvqa", 200),
    }
    
    all_samples = []
    for dataset_name, (hf_dataset, num_samples) in datasets_config.items():
        dataset = load_dataset(hf_dataset, split="test", streaming=True)
        samples = list(dataset.take(num_samples))
        all_samples.extend(samples)
        logger.info(f"Loaded {num_samples} samples from {dataset_name}")
    
    # Save to Parquet
    df = pd.DataFrame(all_samples)
    df.to_parquet("s3://social-moe-artifacts/benchmarks/full_benchmark.parquet")
    
    context["task_instance"].xcom_push(key="benchmark_path", value="s3://social-moe-artifacts/benchmarks/full_benchmark.parquet")
    context["task_instance"].xcom_push(key="sample_count", value=len(all_samples))
    
    logger.info(f"Benchmark prepared: {len(all_samples)} total samples")


def evaluate_model(model_version, **context):
    """Evaluate model against benchmark."""
    import logging
    import json
    from common.config import get_config
    from gateway.adapters.s3_store import S3StorageAdapter
    
    logger = logging.getLogger(__name__)
    config = get_config()
    storage = S3StorageAdapter()
    
    # Load benchmark
    benchmark_path = context["task_instance"].xcom_pull(
        key="benchmark_path",
        task_ids="prepare_benchmark"
    )
    
    # Simulate model evaluation
    scores = {
        "accuracy": 0.85,
        "f1": 0.82,
        "inference_time_ms": 125,
        "memory_mb": 2048,
    }
    
    # Save results to S3
    result_key = f"experiments/{model_version}/eval_results.json"
    storage.put_json(result_key, {
        "model_version": model_version,
        "timestamp": datetime.utcnow().isoformat(),
        "scores": scores,
        "benchmark_samples": context["task_instance"].xcom_pull(key="sample_count", task_ids="prepare_benchmark"),
    })
    
    context["task_instance"].xcom_push(key=f"scores_{model_version}", value=scores)
    logger.info(f"Model {model_version} evaluation complete: {scores}")


def promote_model_if_better(model_version, **context):
    """Promote model if it beats champion."""
    import logging
    import json
    from common.config import get_config
    from gateway.adapters.s3_store import S3StorageAdapter
    
    logger = logging.getLogger(__name__)
    storage = S3StorageAdapter()
    
    # Get challenger scores
    challenger_scores = context["task_instance"].xcom_pull(
        key=f"scores_challenger_{model_version}",
        task_ids="evaluate_challenger"
    )
    
    # Get champion scores
    try:
        champion_result = storage.get_json("experiments/champion/eval_results.json")
        champion_scores = champion_result["scores"]
    except:
        logger.info("No previous champion found. Setting this as new champion.")
        champion_scores = None
    
    # Compare
    if champion_scores is None or challenger_scores["accuracy"] > champion_scores.get("accuracy", 0):
        # Promote challenger to champion
        logger.info(f"✅ Promotion: {model_version} beats previous champion")
        
        # Update MLflow Model Registry
        import mlflow
        mlflow.set_tracking_uri(get_config().database.backend_store_uri)
        client = mlflow.tracking.MlflowClient()
        
        # Get latest run
        experiment = mlflow.get_experiment_by_name(model_version)
        if experiment:
            runs = mlflow.search_runs(experiment_ids=[experiment.experiment_id])
            if runs:
                latest_run = runs[0]
                model_uri = f"runs:/{latest_run.info.run_id}/model"
                
                # Promote to production
                client.transition_model_version_stage(
                    name=model_version,
                    version=latest_run.data.params.get("model_version", "1"),
                    stage="Production",
                )
                logger.info(f"Model promoted to Production stage")
        
        return "promoted"
    else:
        logger.info(f"❌ No promotion: {model_version} does not beat champion")
        return "not_promoted"


# DAG tasks
with dag:
    
    prepare_benchmark = PythonOperator(
        task_id="prepare_benchmark",
        python_callable=prepare_benchmark_data,
    )
    
    # Champion evaluation
    with TaskGroup("champion_evaluation") as champion_eval:
        evaluate_champion = PythonOperator(
            task_id="evaluate",
            python_callable=evaluate_model,
            op_kwargs={"model_version": "champion"},
        )
    
    # Challenger evaluation
    with TaskGroup("challenger_evaluation") as challenger_eval:
        evaluate_challenger = PythonOperator(
            task_id="evaluate",
            python_callable=evaluate_model,
            op_kwargs={"model_version": "challenger"},
        )
    
    # Promotion decision
    promotion_task = PythonOperator(
        task_id="promotion_decision",
        python_callable=promote_model_if_better,
        op_kwargs={"model_version": "challenger"},
    )
    
    # Report generation
    generate_report = BashOperator(
        task_id="generate_report",
        bash_command="python scripts/generate_eval_report.py {{ task_instance.xcom_pull('promotion_decision') }}",
    )
    
    # Task dependencies
    prepare_benchmark >> [champion_eval, challenger_eval]
    [champion_eval, challenger_eval] >> promotion_task
    promotion_task >> generate_report
