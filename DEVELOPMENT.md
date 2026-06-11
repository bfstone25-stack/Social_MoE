# Development Guide for Social-MoE

## Overview

This guide explains how to set up Social-MoE for local development, run tests, debug issues, and understand the codebase architecture.

---

## 1. Local Setup

### 1.1 Prerequisites

- Python 3.10+
- Docker & Docker Compose
- git
- GNU Make (optional)

### 1.2 Clone Repository

```bash
git clone https://github.com/your-org/social-moe.git
cd Social_MoE
```

### 1.3 Environment Configuration

```bash
# Copy template
cp .env.example .env

# Edit with your values
vim .env

# Example values for local development:
# ENV=development
# DEBUG=true
# S3_ENDPOINT_URL=http://localhost:9000
# REDIS_HOST=localhost
# JAEGER_HOST=localhost
```

### 1.4 Start External Services

```bash
# Start all services (PostgreSQL, Redis, MinIO, Jaeger, etc.)
docker-compose up -d

# Verify services are running
docker-compose ps

# Outputs:
# NAME                   STATUS
# social-moe-postgres    Up 2 minutes
# social-moe-redis       Up 2 minutes
# social-moe-minio       Up 2 minutes
# social-moe-jaeger      Up 2 minutes
# social-moe-prometheus  Up 2 minutes
# social-moe-grafana     Up 2 minutes
```

### 1.5 Python Virtual Environment

```bash
# Create virtual environment
python3.10 -m venv venv

# Activate
source venv/bin/activate  # macOS/Linux
# or
.\venv\Scripts\activate   # Windows

# Upgrade pip
pip install --upgrade pip setuptools wheel

# Install dependencies
pip install -r requirements.txt
```

### 1.6 Database Setup

```bash
# Run migrations
alembic upgrade head

# Verify database is accessible
python -c "from sqlalchemy import create_engine; engine = create_engine('postgresql://social_moe:change-me@localhost:5432/social_moe'); print(engine.execute('SELECT 1'))"
```

---

## 2. Running the Application

### 2.1 Start Gateway Server

```bash
# Terminal 1: Start FastAPI server
uvicorn gateway.main:app --reload --host 0.0.0.0 --port 8000

# Output:
# INFO:     Uvicorn running on http://0.0.0.0:8000
# INFO:     Application startup complete
```

### 2.2 Start Mock Worker

```bash
# Terminal 2: Start mock Ray worker (no GPU needed)
python scripts/mock_worker.py --port 50051 --agents 5 --latency 100

# Output:
# INFO:root:Initialized mock_agent_0 with role AgentRole.PLANNER
# INFO:root:Initialized mock_agent_1 with role AgentRole.DEBATE
# ...
```

### 2.3 Access Services

```bash
# Gateway API
curl http://localhost:8000/health

# Grafana (admin/admin)
open http://localhost:3000

# Prometheus
open http://localhost:9090

# Jaeger
open http://localhost:16686

# MinIO Console
open http://localhost:9001 (minioadmin/minioadmin)
```

---

## 3. Testing

### 3.1 Run All Tests

```bash
# Run full test suite with coverage
pytest tests/ -v --cov=. --cov-report=html

# Open coverage report
open htmlcov/index.html
```

### 3.2 Run Specific Tests

```bash
# Test resilience patterns
pytest tests/test_grpc_resilience.py -v

# Test authentication
pytest tests/test_auth.py -v

# Test S3 storage
pytest tests/test_s3_store.py -v

# Test agent implementation
pytest tests/test_agent.py -v

# Test specific test case
pytest tests/test_auth.py::TestAPIKeyAuthenticator::test_valid_api_key -v
```

### 3.3 Test with Specific Markers

```bash
# Only fast tests
pytest -m fast

# Only slow tests
pytest -m slow

# Skip slow tests
pytest -m "not slow"
```

### 3.4 Watch Mode for Continuous Testing

```bash
# Install pytest-watch
pip install pytest-watch

# Auto-run tests on file changes
ptw tests/
```

---

## 4. Code Quality

### 4.1 Formatting

```bash
# Format with Black
black . --line-length=100

# Sort imports
isort . --profile=black

# Check formatting
black . --check
isort . --check-only
```

### 4.2 Linting

```bash
# Lint with flake8
flake8 . --max-line-length=100 --ignore=E203,W503

# Lint with pylint
pylint **/*.py

# Check type hints with mypy (if configured)
mypy . --ignore-missing-imports
```

### 4.3 All-in-one Code Quality Check

```bash
# Run all checks
pre-commit run --all-files

# Or manually:
black . && isort . && flake8 . && pylint **/*.py
```

---

## 5. Debugging

### 5.1 Enable Debug Logging

```bash
# Set DEBUG env var
export DEBUG=true
export LOG_LEVEL=DEBUG

# Restart services
uvicorn gateway.main:app --reload --log-level debug
```

### 5.2 View Logs

```bash
# Gateway logs
docker-compose logs -f social-moe-gateway

# Worker logs
docker-compose logs -f social-moe-worker

# View specific service
docker-compose logs -f social-moe-postgres --tail=100
```

### 5.3 Connect Debugger (VSCode)

Create `.vscode/launch.json`:

```json
{
  "version": "0.2.0",
  "configurations": [
    {
      "name": "Python: Gateway",
      "type": "python",
      "request": "launch",
      "module": "uvicorn",
      "args": [
        "gateway.main:app",
        "--reload"
      ],
      "jinja": true,
      "justMyCode": true,
      "cwd": "${workspaceFolder}"
    },
    {
      "name": "Python: Tests",
      "type": "python",
      "request": "launch",
      "module": "pytest",
      "args": [
        "tests/",
        "-v",
        "--tb=short"
      ],
      "cwd": "${workspaceFolder}"
    }
  ]
}
```

Then press F5 to start debugging.

### 5.4 Breakpoints

```python
# Add breakpoint in code
import pdb; pdb.set_trace()  # Python 3.6
breakpoint()  # Python 3.7+

# Or in VSCode: Click line number to set breakpoint
```

### 5.5 Inspect Variables

```python
# In debugger console:
(Pdb) p variable_name        # Print variable
(Pdb) pp dict_variable       # Pretty-print
(Pdb) l                       # List source code
(Pdb) n                       # Next line
(Pdb) s                       # Step into function
(Pdb) c                       # Continue
```

---

## 6. API Testing

### 6.1 Test with cURL

```bash
# Health check
curl -X GET http://localhost:8000/health

# Reasoning request
curl -X POST http://localhost:8000/reason \
  -H "X-API-Key: dev-key" \
  -H "Content-Type: application/json" \
  -d '{
    "task_id": "task_001",
    "task_description": "Analyze customer feedback sentiment",
    "agents_count": 5
  }'

# Agent chat
curl -X POST "http://localhost:8000/chat?agent_id=agent_1&message=hello" \
  -H "X-API-Key: dev-key"

# Get metrics
curl http://localhost:8000/metrics \
  -H "X-API-Key: dev-key"
```

### 6.2 Test with Python Requests

```python
import requests
import json

API_URL = "http://localhost:8000"
API_KEY = "dev-key"

headers = {"X-API-Key": API_KEY, "Content-Type": "application/json"}

# Test reasoning
response = requests.post(
    f"{API_URL}/reason",
    headers=headers,
    json={
        "task_id": "test_001",
        "task_description": "Test reasoning",
        "agents_count": 5
    }
)

print("Status:", response.status_code)
print("Response:", json.dumps(response.json(), indent=2))
```

### 6.3 Test with Postman

1. Import collection: `postman_collection.json` (if included)
2. Set environment variable: `API_KEY=dev-key`
3. Run requests

---

## 7. Database Operations

### 7.1 Connect to Database

```bash
# Using psql
psql postgresql://social_moe:change-me@localhost:5432/social_moe

# Using DBeaver (GUI)
# Server: localhost:5432
# Database: social_moe
# Username: social_moe
```

### 7.2 Run Migrations

```bash
# Create new migration
alembic revision --autogenerate -m "Add new column"

# Review generated migration
cat alembic/versions/xxxxx_add_new_column.py

# Apply migration
alembic upgrade head

# Rollback
alembic downgrade -1
```

### 7.3 Database Queries

```bash
# Inside psql shell:
SELECT * FROM users;
SELECT * FROM experiments;
SELECT * FROM agent_communications;
```

---

## 8. Redis Operations

### 8.1 Connect to Redis

```bash
# Using redis-cli
redis-cli -h localhost -p 6379

# Commands:
PING                    # Test connection
KEYS *                  # List all keys
GET key_name            # Get value
SET key_name value      # Set value
DEL key_name            # Delete key
FLUSHDB                 # Clear database
```

### 8.2 Monitor Redis

```bash
# Monitor commands in real-time
redis-cli MONITOR

# Get stats
redis-cli INFO

# Check memory usage
redis-cli INFO memory
```

---

## 9. Architecture Understanding

### 9.1 Request Flow

```
User Request
    ↓
[FastAPI Gateway] (gateway/main.py)
    ├─ Authentication (middleware/auth.py)
    ├─ PII Scrubbing (adapters/pii_scrubber.py)
    ├─ Rate Limiting
    └─ Telemetry (common/telemetry.py)
    ↓
[gRPC Client] (gateway/adapters/grpc_client.py)
    ├─ Circuit Breaker
    ├─ Exponential Backoff Retry
    └─ Resilience Patterns
    ↓
[Ray Worker] (worker/ray_serve_app.py)
    ├─ Agent Initialization (app/core/agent.py)
    ├─ Reasoning Loop
    ├─ Norm Checking
    └─ Communication
    ↓
[Storage Layer]
    ├─ Redis Cache (adapters/redis_store.py)
    ├─ S3 Storage (adapters/s3_store.py)
    └─ PostgreSQL
    ↓
[Observability]
    ├─ Metrics (common/metrics.py)
    ├─ Tracing (common/telemetry.py)
    └─ Logging
    ↓
Response Back to User
```

### 9.2 Key Components

| Module | Purpose | Key Classes |
|--------|---------|-------------|
| `common/config.py` | Configuration management | `Config`, `get_config()` |
| `common/metrics.py` | Prometheus metrics | `MetricsRegistry` |
| `common/telemetry.py` | Jaeger tracing | `init_tracing()`, `trace_operation` |
| `gateway/main.py` | HTTP API | FastAPI app, endpoints |
| `gateway/middleware/auth.py` | Authentication | `APIKeyAuthenticator`, `RateLimiter` |
| `gateway/adapters/` | Storage & clients | S3, Redis, gRPC adapters |
| `app/core/agent.py` | Agent implementation | `SocialMoEAgent`, role/stage/modality |
| `worker/ray_serve_app.py` | Distributed workers | `SocialMoEWorker`, `SocialMoEWorkflow` |

### 9.3 Data Flow Example

```
POST /reason
  Request: {
    "task_id": "task_001",
    "task_description": "Analyze sentiment",
    "agents_count": 10
  }
  
  Gateway:
    ✓ Authenticate with API key
    ✓ Scrub PII from description
    ✓ Check rate limit
    ✓ Start telemetry span
    
  Worker (via gRPC):
    ✓ Initialize 10 agents with roles
    ✓ Each agent observes task
    ✓ Agents reason and communicate
    ✓ Norm graph checks actions
    ✓ Aggregate responses
    
  Response: {
    "task_id": "task_001",
    "status": "completed",
    "agent_responses": {...},
    "reasoning_time_ms": 250,
    "consensus": {...},
    "risks": {...}
  }
```

---

## 10. Performance Profiling

### 10.1 Profile Code

```python
# Using cProfile
python -m cProfile -s cumulative -m gateway.main

# View in snakeviz
pip install snakeviz
python -m cProfile -o profile.prof -m gateway.main
snakeviz profile.prof
```

### 10.2 Memory Profiling

```python
# Install memory profiler
pip install memory-profiler

# Profile function
@profile
def my_function():
    pass

# Run
python -m memory_profiler script.py
```

### 10.3 Load Testing

```bash
# Install locust
pip install locust

# Run load test
locust -f tests/load_test.py -u 100 -r 10

# Access UI at http://localhost:8089
```

---

## 11. Common Tasks

### 11.1 Add New Endpoint

1. Create endpoint in `gateway/main.py`
2. Add authentication/validation
3. Add telemetry context
4. Add tests in `tests/test_gateway_endpoints.py`

### 11.2 Add New Agent Role

1. Add to `AgentRole` enum in `app/core/agent.py`
2. Update routing logic in `RoleSlicedMixtureOfExperts`
3. Add tests in `tests/test_agent.py`

### 11.3 Add New Storage Adapter

1. Create new class in `gateway/adapters/`
2. Implement required methods
3. Add error handling
4. Add tests in `tests/`

### 11.4 Fix a Bug

1. Write failing test first (TDD)
2. Run test to confirm it fails
3. Implement fix
4. Run test to confirm it passes
5. Run full test suite
6. Commit with reference to issue

---

## 12. Documentation

### 12.1 Code Documentation

```python
def reason(self, task: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute reasoning on a task using mixture of experts.
    
    Args:
        task: Dict with 'description', 'data', etc.
        
    Returns:
        Dict with reasoning results and metadata.
        
    Raises:
        ValueError: If task_description is empty
        TimeoutError: If reasoning exceeds 5 minutes
        
    Example:
        >>> agent = SocialMoEAgent("agent_1", AgentRole.PLANNER, 4)
        >>> result = agent.reason({"description": "Plan a project"})
        >>> print(result["status"])
        "completed"
    """
```

### 12.2 Update README

Keep README.md updated with:
- New features added
- Breaking changes
- Configuration changes
- New dependencies

---

## 13. Useful Commands

```bash
# View all logs in real-time
docker-compose logs -f

# Restart a service
docker-compose restart social-moe-postgres

# Remove and recreate services
docker-compose down -v && docker-compose up -d

# SSH into container
docker-compose exec social-moe-postgres bash

# Check service health
docker-compose ps

# Update all services
docker-compose pull && docker-compose up -d

# Run pytest with specific parallelization
pytest -n 4  # 4 workers

# Generate requirements.txt
pip freeze > requirements.txt
```

---

## 14. Troubleshooting

### Services won't start

```bash
# Check Docker is running
docker ps

# Check port conflicts
lsof -i :8000
lsof -i :5432

# Rebuild containers
docker-compose build --no-cache
docker-compose up -d
```

### Tests failing

```bash
# Run with verbose output
pytest -vv

# Run with print statements visible
pytest -s

# Run specific test with debug
pytest tests/test_auth.py::TestAPIKeyAuthenticator::test_valid_api_key -vv -s

# Check environment variables
python -c "import os; print(os.environ)"
```

### Memory issues

```bash
# Check available memory
docker stats

# Increase Docker memory
# Docker Desktop: Preferences → Resources → Memory

# Reduce test parallelization
pytest -n 0  # No parallelization
```

---

## 15. Resources

- Python: https://docs.python.org/3.10/
- FastAPI: https://fastapi.tiangolo.com/
- SQLAlchemy: https://docs.sqlalchemy.org/
- Ray: https://docs.ray.io/
- Kubernetes: https://kubernetes.io/docs/
- Docker: https://docs.docker.com/

---

## Support

Questions or issues? 
- Check existing GitHub issues
- Ask in team Slack/Discord
- Email: dev@example.com
