# Social-MoE: Enterprise Production AI System

## Overview

This is a production-grade implementation of the **Social-MoE** (Socially-Constrained Mixture-of-Experts) architecture, based on the research paper by Fan Shi. It addresses the critical engineering challenges of deploying multi-agent LLM systems at scale with proper governance, observability, and reliability.

### Core Innovation

**Social-MoE** introduces four key components that work together:

1. **Role-Sliced Mixture-of-Experts (R-MoE)** — Intelligent expert routing based on role, task stage, and data modality
2. **Bayesian Theory-of-Mind (ToM)** — Online inference of agent intentions and competence
3. **Constitutional Norm Graph (CNG)** — Ethical constraints encoded as soft/hard rules
4. **Decentralized Communication Bus (Dec-Bus)** — Pub/Sub + Blackboard for efficient agent coordination

---

## 8 Pillars of Enterprise AI Production

This system implements all 8 critical areas needed for production AI:

### 1. **Scalability**
- Horizontal scaling via Kubernetes HPA (1→8 gateway pods)
- GPU autoscaling with Ray/KubeRay (1→4 worker pods)
- Parallel expert inference (~3× faster)
- Async FastAPI + gRPC for handling hundreds of concurrent requests

**Files:** `infra/k8s/gateway/deployment.yaml`, `infra/k8s/ray/cluster.yaml`

### 2. **Security**
- Multi-key API authentication with org/tier support
- Sliding-window rate limiting (20 req/min per key)
- PII scrubbing on inputs/outputs (email, phone, SSN, credit cards)
- Kubernetes Secrets for credential management
- HTTPS + NGINX Ingress with cert-manager

**Files:** `gateway/middleware/auth.py`, `gateway/adapters/pii_scrubber.py`

### 3. **Observability** (Three Pillars)

| Pillar | Tool | Question | Files |
|--------|------|----------|-------|
| **Metrics** | Prometheus + Grafana | "Is system healthy overall?" | `common/metrics.py` |
| **Tracing** | Jaeger + OpenTelemetry | "What happened in this request?" | `common/telemetry.py` |
| **Experiments** | MLflow | "Which model version won?" | `airflow/dags/dag_model_promotion.py` |

- 6 live dashboards: Airflow (8080), MLflow (5001), Grafana (3000), Prometheus (9090), Jaeger (16686), MinIO (9001)

### 4. **Resilience**
- **Circuit Breaker** (3-state: CLOSED→OPEN→HALF_OPEN)
  - Trips after 5 failures, recovers after 30s
  - Protects workers from cascading load
- **Exponential Backoff Retry** (1s → 2s → 4s)
  - Only retries transient errors (UNAVAILABLE, DEADLINE_EXCEEDED)
- **Graceful Degradation**
  - Failed gRPC calls return None instead of crashing
  - System provides partial results

**Files:** `gateway/adapters/grpc_client.py`, `tests/test_grpc_resilience.py`

### 5. **Agent Orchestration**
- **LangGraph** stateful workflow engine
- Multi-step reasoning: generate → verify → router → execute
- Built-in node graph: initialize → reasoning_loop → norm_check → finalize
- Ray actors for distributed agent execution

**Files:** `worker/ray_serve_app.py`, `app/core/agent.py`

### 6. **Storage Architecture**

| Layer | Technology | What | Why |
|-------|-----------|------|-----|
| **Object Store** | MinIO/S3 | Images, artifacts, Parquet reports | Cheap, scalable, AWS-compatible |
| **Cache** | Redis | Inference results by (image, question) | Avoid re-running GPU inference |
| **Experiment DB** | MLflow (SQLite → Cloud SQL) | Run params, metrics, versions | Compare experiments over time |
| **Analytics** | Parquet (Spark/Ray Data) | Aggregated metrics per hyperparam | Columnar, fast for queries |

**Files:** `gateway/adapters/s3_store.py`, `gateway/adapters/redis_store.py`

### 7. **Model Lifecycle Management**
- **Champion-Challenger Pattern** — New models tested before promotion
- **MLflow Model Registry** — Staging → Production → Archived
- **Automated Benchmark Evaluation** — 4000 samples across 8 datasets (VQAv2, GQA, TextCaps, DocVQA, etc.)
- **DVC for Data** — Large file versioning without git bloat

**Files:** `airflow/dags/dag_model_promotion.py`, `data_ops/datasets/registry.py`

### 8. **CI/CD & DevEx**
- **5-Stage Pipeline** (GitHub Actions)
  - Lint → Test → Build → Publish → Deploy
  - Deploy only on merge to main
- **Multi-registry push** — ghcr.io for each service (gateway, worker, etc.)
  - SHA tags for full traceability
- **One-command deploy** — `kubectl apply -k infra/k8s/`
- **Local dev** — `docker-compose.yml` with mock worker (no GPU needed)

**Files:** `.github/workflows/ci.yml`, `infra/k8s/kustomization.yaml`

---

## Quick Start

### 1. Local Development (Docker Compose)

```bash
# Clone & setup
git clone <repo>
cd Social_MoE
cp .env.example .env
# Edit .env with your values

# Start stack
docker-compose up -d

# Services available:
# Gateway: http://localhost:8000
# Grafana: http://localhost:3000 (admin/admin)
# MLflow: http://localhost:5001
# Jaeger: http://localhost:16686
# MinIO: http://localhost:9001 (minioadmin/minioadmin)
```

### 2. Kubernetes Deployment

```bash
# Deploy entire stack
kubectl apply -f infra/k8s/secrets.yaml
kubectl apply -f infra/k8s/configmap.yaml
kubectl apply -f infra/k8s/gateway/deployment.yaml
kubectl apply -f infra/k8s/ray/cluster.yaml

# Check status
kubectl get pods -l app=social-moe-gateway
kubectl logs -f deployment/social-moe-gateway

# Test API
kubectl port-forward svc/social-moe-gateway 8000:8000
curl -X GET http://localhost:8000/health \
  -H "X-API-Key: dev-key"
```

### 3. API Usage

```bash
# Health check
curl -X GET http://localhost:8000/health

# Reasoning request
curl -X POST http://localhost:8000/reason \
  -H "X-API-Key: your-api-key" \
  -H "Content-Type: application/json" \
  -d '{
    "task_id": "task-001",
    "task_description": "Analyze sentiment of customer feedback",
    "agents_count": 10
  }'

# Agent communication
curl -X POST "http://localhost:8000/chat?agent_id=agent_1&message=hello" \
  -H "X-API-Key: your-api-key"

# Get metrics
curl http://localhost:8000/metrics \
  -H "X-API-Key: your-api-key"
```

---

## Project Structure

```
Social_MoE/
├── common/                          # Shared utilities
│   ├── config.py                   # Configuration management
│   ├── metrics.py                  # Prometheus metrics
│   └── telemetry.py                # Jaeger tracing
│
├── gateway/                         # API gateway (FastAPI)
│   ├── main.py                     # Gateway server
│   ├── middleware/
│   │   └── auth.py                 # Authentication & rate limiting
│   └── adapters/
│       ├── s3_store.py             # S3/MinIO storage
│       ├── redis_store.py          # Redis caching
│       ├── pii_scrubber.py         # PII redaction
│       └── grpc_client.py          # Resilient gRPC client
│
├── worker/                          # Ray Serve workers
│   └── ray_serve_app.py            # LangGraph orchestration
│
├── app/                             # Core application logic
│   ├── core/
│   │   └── agent.py                # Social-MoE agent implementation
│   ├── storage.py                  # Blackboard memory
│   └── config.py                   # App configuration
│
├── airflow/                         # Orchestration DAGs
│   └── dags/
│       └── dag_model_promotion.py  # Champion-Challenger pipeline
│
├── data_ops/                        # Data operations
│   ├── etl_jobs/                   # ETL pipeline code
│   └── datasets/
│       └── registry.py             # Benchmark dataset registry
│
├── infra/                           # Infrastructure as Code
│   ├── k8s/                        # Kubernetes manifests
│   │   ├── gateway/
│   │   │   └── deployment.yaml     # Gateway deployment + HPA
│   │   ├── ray/
│   │   │   └── cluster.yaml        # Ray cluster
│   │   ├── configmap.yaml          # Configuration
│   │   └── secrets.yaml            # Secrets
│   └── monitoring/
│       ├── prometheus.yml          # Prometheus config
│       └── grafana/
│           └── provisioning/       # Grafana dashboards
│
├── docker/                          # Docker images
│   ├── gateway.Dockerfile          # Gateway image
│   └── worker.Dockerfile           # Worker image
│
├── .github/
│   └── workflows/
│       └── ci.yml                  # GitHub Actions CI/CD
│
├── tests/                           # Unit & integration tests
│   └── test_grpc_resilience.py    # Resilience pattern tests
│
├── scripts/                         # Utility scripts
│   ├── mock_worker.py              # Local dev worker
│   └── run_benchmark_eval.py       # Benchmark evaluation
│
├── requirements.txt                 # Python dependencies
├── docker-compose.yml              # Local dev stack
├── .env.example                    # Configuration template
└── README.md                        # This file
```

---

## Key Features by Architecture Layer

### 1. **R-MoE (Expert Routing)**

```python
# Contextual embeddings guide expert selection
context = ContextualEmbedding(
    role="planning",      # Who is reasoning?
    stage="synthesis",    # Where are we in the workflow?
    modality="code"       # What data are we working with?
)

# Gating network computes weights
alphas = softmax(Wg[Φ(x) || e_r || e_s || e_m])
f(x) = Σ α_k * f_k(x)  # Weighted expert combination
```

### 2. **Bayesian ToM (Social Understanding)**

```python
# Online belief update from observed messages
p(θ | a_{1:t}) ∝ p(a_{1:t} | θ) p(θ)

# Agents track beliefs about peers
beliefs = {
    agent_id: BeliefState(
        competence=0.85,
        trustworthiness=0.90,
        goals={...}
    )
}

# Selective communication based on beliefs
partners = select_partners(beliefs, top_k=3)
```

### 3. **Constitutional Norm Graph (CNG)**

```python
# Encoded ethical rules with soft/hard constraints
norms = {
    "data_privacy": {
        "type": "hard",           # Must never break
        "penalty": float('inf'),  # Immediate veto
    },
    "truthfulness": {
        "type": "soft",           # Prefer but not required
        "penalty": 0.15,          # Reduce likelihood
    },
}

# During action generation:
allowed, penalty = norm_graph.check_action(action, context)
p̃(y | x) ∝ p(y | x) exp(-λ * violations(y))
```

### 4. **Dec-Bus (Decentralized Communication)**

```python
# Topic-based pub/sub + shared blackboard
Dec-Bus = {
    "topics": [
        "/plan/*",      # Planning updates
        "/risk/*",      # Risk assessments
        "/vision/*",    # Visual analysis
    ],
    "blackboard": {
        "task_graphs": {...},      # Persistent artifacts
        "ci_logs": {...},
        "perception_maps": {...},
    }
}

# ToM guides subscription, CNG throttles channels
subscribe(agent_i, select_topics(role_i, stage_i))
if overload(): throttle(topic, k)
```

---

## Monitoring & Observability

### Metrics Dashboard (Grafana → Prometheus)

```
social_moe_requests_total{endpoint, status}
social_moe_request_latency_seconds{endpoint}
social_moe_errors_total{error_type}
social_moe_agents_active
social_moe_communication_tokens_total{channel}
social_moe_norm_violations_total{norm_type, severity}
social_moe_expert_activations_total{expert_type}
social_moe_cache_hits_total{cache_type}
social_moe_cache_misses_total{cache_type}
social_moe_gpu_utilization_percent{worker_id}
social_moe_queue_depth
```

### Tracing (Jaeger UI)

```
Request Timeline:
  ├─ HTTP /reason [50ms]
  │  ├─ initialize_agents [5ms]
  │  ├─ reasoning_loop [40ms]
  │  │  ├─ expert_activation_planning [12ms]
  │  │  ├─ expert_activation_code [15ms]
  │  │  └─ agent_communication [8ms]
  │  ├─ norm_check [3ms]
  │  └─ finalize [2ms]
  └─ gRPC /Worker [120ms total]
```

### Experiments (MLflow)

```
Run: mlflow_run_001
├─ Parameters
│  ├─ num_agents: 50
│  ├─ beam_size: 3
│  └─ alpha: 0.7
├─ Metrics
│  ├─ accuracy: 0.87
│  ├─ communication_cost: 1230 tokens
│  ├─ norm_violations: 0
│  └─ recovery_time_ms: 45
└─ Artifacts
   ├─ model.pth
   └─ evaluation_report.json
```

---

## Testing

```bash
# Run all tests
pytest tests/ -v --cov=. --cov-report=html

# Test resilience patterns
pytest tests/test_grpc_resilience.py -v

# Test with external services
pytest tests/ -v \
  --redis-host=localhost \
  --s3-endpoint=http://localhost:9000
```

---

## Deployment Checklist

- [ ] Configure `.env` with production values
- [ ] Set up Kubernetes cluster (EKS, GKE, AKS)
- [ ] Create secrets in Kubernetes
- [ ] Configure DNS for HTTPS/cert-manager
- [ ] Set up CloudWatch/ELK logging
- [ ] Configure IAM roles for services
- [ ] Run migrations: `alembic upgrade head`
- [ ] Deploy: `kubectl apply -k infra/k8s/`
- [ ] Verify: `kubectl logs -f deployment/social-moe-gateway`
- [ ] Run smoke tests
- [ ] Set up alerting (PagerDuty integration)

---

## Troubleshooting

### Gateway not responding
```bash
kubectl logs deployment/social-moe-gateway
kubectl describe pod <pod-name>
kubectl port-forward svc/social-moe-gateway 8000:8000
curl http://localhost:8000/health
```

### High latency
```bash
# Check circuit breaker state
curl http://localhost:8000/metrics | grep circuit_breaker

# Check Ray queue depth
curl http://localhost:8000/metrics | grep queue_depth

# View traces in Jaeger
# http://localhost:16686
```

### Out of memory
```bash
# Check pod usage
kubectl top pod -l app=social-moe-gateway

# Increase limits in deployment.yaml
resources:
  limits:
    memory: "1Gi"

# Restart pods
kubectl rollout restart deployment/social-moe-gateway
```

---

## Contributing

1. Create feature branch: `git checkout -b feature/my-feature`
2. Write tests: `pytest tests/`
3. Format code: `black . && isort .`
4. Lint: `flake8 . && pylint **/*.py`
5. Submit PR with description

---

## License

Based on research paper: "Social-MoE: Multi-Agent Expert Architecture with Social Reasoning and Normative Autonomy" by Fan Shi.

---

## Support

- 📧 Email: ops@example.com
- 📊 Dashboards: Grafana (localhost:3000), MLflow (localhost:5001)
- 🔍 Traces: Jaeger (localhost:16686)
- 📈 Metrics: Prometheus (localhost:9090)
