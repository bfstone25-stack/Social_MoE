# API Documentation for Social-MoE

## Overview

Social-MoE gateway provides a RESTful HTTP API for submitting reasoning tasks, querying agent state, and monitoring system health. All endpoints require authentication via API key.

**Base URL:** `http://localhost:8000` (development) or `https://api.social-moe.example.com` (production)

**Authentication:** All endpoints require `X-API-Key` header

---

## Authentication

### API Key Format

```
X-API-Key: your-api-key-here
```

### Example Request

```bash
curl -X GET http://localhost:8000/health \
  -H "X-API-Key: your-api-key"
```

### API Key Response

Authenticated requests include org and tier in context:

```python
{
  "org": "acme",
  "tier": "premium",
  "rate_limit": 1000  # requests per minute
}
```

---

## Endpoints

### 1. Health Check

**Endpoint:** `GET /health`

**Purpose:** Check system health and readiness

**Authentication:** Required

**Response:**

```json
{
  "status": "healthy",
  "timestamp": "2024-01-15T10:30:00Z",
  "uptime_seconds": 3600,
  "services": {
    "redis": "healthy",
    "postgres": "healthy",
    "ray_workers": "healthy"
  }
}
```

**Status Codes:**
- `200 OK` - System is healthy
- `503 Service Unavailable` - Critical service down

**Example:**

```bash
curl -X GET http://localhost:8000/health \
  -H "X-API-Key: dev-key"
```

---

### 2. Reasoning Request

**Endpoint:** `POST /reason`

**Purpose:** Submit a task for multi-agent reasoning

**Authentication:** Required

**Request Body:**

```json
{
  "task_id": "task_001",
  "task_description": "Analyze customer feedback and provide sentiment analysis with risk assessment",
  "agents_count": 10,
  "max_reasoning_time_seconds": 300,
  "constraints": {
    "data_privacy": "strict",
    "reasoning_depth": "thorough"
  }
}
```

**Request Fields:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `task_id` | string | ✓ | Unique task identifier (alphanumeric + hyphens) |
| `task_description` | string | ✓ | Task description (max 10,000 chars) |
| `agents_count` | integer | ✓ | Number of agents to involve (1-512) |
| `max_reasoning_time_seconds` | integer | ✗ | Timeout for reasoning (default: 300) |
| `constraints` | object | ✗ | Optional constraints on reasoning |

**Response (200 OK):**

```json
{
  "task_id": "task_001",
  "status": "completed",
  "reasoning_time_ms": 2450,
  "agents_involved": [
    {
      "agent_id": "agent_1",
      "role": "planner",
      "expertise_match": 0.92,
      "analysis": "Initial planning phase..."
    },
    {
      "agent_id": "agent_2",
      "role": "code",
      "expertise_match": 0.88,
      "analysis": "Code validation passed..."
    }
  ],
  "consensus": {
    "agreement_score": 0.87,
    "majority_view": "Sentiment is positive with minor concerns",
    "confidence": 0.91,
    "dissenting_agents": ["agent_3"]
  },
  "risks": {
    "risk_score": 0.12,
    "identified_risks": [
      {
        "type": "data_quality",
        "severity": "low",
        "description": "Some feedback entries were truncated"
      }
    ],
    "mitigations": ["Request complete feedback dataset", "Cross-validate with additional sources"]
  },
  "norm_violations": [],
  "communication_summary": {
    "total_messages": 47,
    "total_tokens": 12340,
    "key_discussions": ["problem_definition", "solution_validation"]
  },
  "artifacts": {
    "reasoning_trace": "s3://social-moe-artifacts/task_001/trace.json",
    "agent_beliefs": "s3://social-moe-artifacts/task_001/beliefs.json"
  }
}
```

**Status Codes:**
- `200 OK` - Reasoning completed successfully
- `202 Accepted` - Request accepted, check status later
- `400 Bad Request` - Invalid request format
- `401 Unauthorized` - Invalid API key
- `429 Too Many Requests` - Rate limit exceeded
- `500 Internal Server Error` - Server error during processing

**Example:**

```bash
curl -X POST http://localhost:8000/reason \
  -H "X-API-Key: your-api-key" \
  -H "Content-Type: application/json" \
  -d '{
    "task_id": "sentiment_analysis_001",
    "task_description": "Analyze customer feedback for our Q4 product launch",
    "agents_count": 10
  }'
```

---

### 3. Chat with Agent

**Endpoint:** `POST /chat`

**Purpose:** Have a multi-turn conversation with a specific agent

**Authentication:** Required

**Query Parameters:**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `agent_id` | string | ✓ | ID of target agent |
| `message` | string | ✓ | Message to send to agent |
| `turn_limit` | integer | ✗ | Max turns in conversation (default: 10) |

**Request:**

```bash
POST /chat?agent_id=agent_1&message=What%20is%20your%20analysis%3F
```

**Response (200 OK):**

```json
{
  "agent_id": "agent_1",
  "role": "planner",
  "message": "Your analysis shows three main patterns in customer sentiment: positive reactions to new features, concerns about pricing, and requests for better documentation.",
  "confidence": 0.88,
  "reasoning_steps": [
    "Analyzed 500 feedback entries",
    "Categorized by theme",
    "Computed sentiment scores",
    "Identified outliers and consensus"
  ],
  "follow_up_questions": [
    "Would you like me to dive deeper into the pricing concerns?",
    "Should we compare with competitor feedback?"
  ],
  "timestamp": "2024-01-15T10:35:00Z"
}
```

**Status Codes:**
- `200 OK` - Message processed successfully
- `400 Bad Request` - Invalid agent_id or message
- `404 Not Found` - Agent does not exist
- `401 Unauthorized` - Invalid API key

**Example:**

```bash
curl -X POST "http://localhost:8000/chat?agent_id=agent_1" \
  -H "X-API-Key: your-api-key" \
  -H "Content-Type: application/json" \
  -d '{"message": "Can you summarize your findings?"}'
```

---

### 4. Get Metrics

**Endpoint:** `GET /metrics`

**Purpose:** Get Prometheus-format metrics for monitoring

**Authentication:** Required

**Response:** Prometheus text format (Content-Type: text/plain)

```
# HELP http_requests_total Total HTTP requests
# TYPE http_requests_total counter
http_requests_total{endpoint="/reason",method="POST",status="200"} 1234

# HELP http_request_duration_seconds HTTP request duration
# TYPE http_request_duration_seconds histogram
http_request_duration_seconds_bucket{le="0.1",endpoint="/reason"} 150
http_request_duration_seconds_bucket{le="0.5",endpoint="/reason"} 450
http_request_duration_seconds_bucket{le="1.0",endpoint="/reason"} 600

# HELP social_moe_agents_active Active agents
# TYPE social_moe_agents_active gauge
social_moe_agents_active 42

# HELP social_moe_norm_violations_total Norm violations
# TYPE social_moe_norm_violations_total counter
social_moe_norm_violations_total{norm_type="data_privacy",severity="high"} 2
social_moe_norm_violations_total{norm_type="truthfulness",severity="low"} 15
```

**Query Parameters:**

| Parameter | Type | Description |
|-----------|------|-------------|
| `filter` | string | Filter metrics by name pattern (e.g., "requests") |

**Status Codes:**
- `200 OK` - Metrics retrieved successfully
- `401 Unauthorized` - Invalid API key

**Example:**

```bash
# Get all metrics
curl http://localhost:8000/metrics \
  -H "X-API-Key: your-api-key"

# Get specific metrics
curl "http://localhost:8000/metrics?filter=requests" \
  -H "X-API-Key: your-api-key"

# Import into Prometheus
# Add to prometheus.yml:
# scrape_configs:
#   - job_name: 'social-moe'
#     static_configs:
#       - targets: ['localhost:8000']
#     params:
#       extra_token:
#         - 'X-API-Key: your-api-key'
```

---

### 5. Get Agent State

**Endpoint:** `GET /agents/{agent_id}/state`

**Purpose:** Get current state of a specific agent

**Authentication:** Required

**Path Parameters:**

| Parameter | Type | Description |
|-----------|------|-------------|
| `agent_id` | string | ID of agent |

**Response (200 OK):**

```json
{
  "agent_id": "agent_1",
  "role": "planner",
  "current_stage": "synthesis",
  "beliefs": {
    "agent_2": {
      "competence": 0.92,
      "trustworthiness": 0.88,
      "goals": ["generate_solutions", "validate_feasibility"]
    },
    "agent_3": {
      "competence": 0.85,
      "trustworthiness": 0.80,
      "goals": ["identify_risks"]
    }
  },
  "recent_communications": [
    {
      "from": "agent_2",
      "timestamp": "2024-01-15T10:34:50Z",
      "message": "I've generated 5 potential solutions"
    }
  ],
  "norm_violations": [],
  "active_tasks": ["task_001"],
  "memory_usage_mb": 128.5
}
```

**Status Codes:**
- `200 OK` - State retrieved successfully
- `404 Not Found` - Agent does not exist
- `401 Unauthorized` - Invalid API key

**Example:**

```bash
curl -X GET http://localhost:8000/agents/agent_1/state \
  -H "X-API-Key: your-api-key"
```

---

### 6. Terminate Agent

**Endpoint:** `POST /agents/{agent_id}/terminate`

**Purpose:** Cleanly shutdown an agent and save its state

**Authentication:** Required

**Path Parameters:**

| Parameter | Type | Description |
|-----------|------|-------------|
| `agent_id` | string | ID of agent to terminate |

**Response (200 OK):**

```json
{
  "agent_id": "agent_1",
  "status": "terminated",
  "final_state_saved": true,
  "state_location": "s3://social-moe-artifacts/agent_states/agent_1_final.json",
  "timestamp": "2024-01-15T10:36:00Z"
}
```

**Status Codes:**
- `200 OK` - Agent terminated successfully
- `404 Not Found` - Agent does not exist
- `401 Unauthorized` - Invalid API key

**Example:**

```bash
curl -X POST http://localhost:8000/agents/agent_1/terminate \
  -H "X-API-Key: your-api-key"
```

---

## Error Responses

### Error Response Format

```json
{
  "error_code": "INVALID_REQUEST",
  "message": "Invalid request format",
  "details": {
    "field": "task_description",
    "issue": "Must be between 1 and 10000 characters"
  },
  "timestamp": "2024-01-15T10:30:00Z",
  "request_id": "req_abc123"
}
```

### Common Error Codes

| Code | Status | Description |
|------|--------|-------------|
| `UNAUTHORIZED` | 401 | Invalid or missing API key |
| `RATE_LIMIT_EXCEEDED` | 429 | Too many requests |
| `INVALID_REQUEST` | 400 | Malformed request body |
| `VALIDATION_ERROR` | 422 | Request validation failed |
| `NOT_FOUND` | 404 | Resource not found |
| `INTERNAL_ERROR` | 500 | Server error |
| `SERVICE_UNAVAILABLE` | 503 | Service temporarily down |

---

## Rate Limiting

### Headers

Responses include rate limit information:

```
X-RateLimit-Limit: 100
X-RateLimit-Remaining: 75
X-RateLimit-Reset: 1705308600
```

### Rate Limit Behavior

- **Basic tier:** 20 requests/minute per API key
- **Premium tier:** 1000 requests/minute per API key
- **Limits reset** at the top of each minute
- **Rate limiting is per organization**, not per API key

### Exceeding Limits

When rate limit is exceeded, the API returns:

```json
{
  "error_code": "RATE_LIMIT_EXCEEDED",
  "message": "Rate limit exceeded: 20 requests per minute",
  "retry_after_seconds": 45,
  "timestamp": "2024-01-15T10:31:00Z"
}
```

HTTP Status: `429 Too Many Requests`

---

## Async Operations

Some operations may take longer and support asynchronous completion:

### Polling Pattern

```bash
# Submit request
RESPONSE=$(curl -X POST http://localhost:8000/reason \
  -H "X-API-Key: your-api-key" \
  -d '{...}')

# Extract task ID
TASK_ID=$(echo $RESPONSE | jq -r '.task_id')

# Poll for completion (max 30s with 2s intervals)
for i in {1..15}; do
  STATUS=$(curl http://localhost:8000/tasks/$TASK_ID/status \
    -H "X-API-Key: your-api-key")
  
  if [ $(echo $STATUS | jq -r '.status') == "completed" ]; then
    echo "Task completed!"
    break
  fi
  
  sleep 2
done
```

---

## Pagination

List endpoints support pagination:

### Query Parameters

| Parameter | Type | Default | Max |
|-----------|------|---------|-----|
| `limit` | integer | 50 | 1000 |
| `offset` | integer | 0 | - |

### Example

```bash
# Get first 50 items
curl "http://localhost:8000/agents?limit=50&offset=0"

# Get next 50
curl "http://localhost:8000/agents?limit=50&offset=50"
```

### Response

```json
{
  "items": [...],
  "limit": 50,
  "offset": 0,
  "total": 1234,
  "has_more": true
}
```

---

## Timeouts

### Request Timeouts

- HTTP requests timeout after **30 seconds**
- Reasoning operations timeout after **5 minutes** (configurable)
- Idle connections closed after **90 seconds**

### Handling Timeouts

If a request times out, retry with exponential backoff:

```python
import requests
from time import sleep

max_retries = 3
base_delay = 1

for attempt in range(max_retries):
    try:
        response = requests.post(
            'http://localhost:8000/reason',
            headers={'X-API-Key': 'your-key'},
            json={...},
            timeout=30
        )
        break
    except requests.Timeout:
        if attempt < max_retries - 1:
            delay = base_delay * (2 ** attempt)
            print(f"Retry in {delay}s...")
            sleep(delay)
        else:
            raise
```

---

## Example Workflows

### Workflow 1: Simple Reasoning Task

```python
import requests
import time

API_URL = "http://localhost:8000"
API_KEY = "your-api-key"

def reason_with_agents(description, num_agents=5):
    # Submit reasoning request
    response = requests.post(
        f"{API_URL}/reason",
        headers={"X-API-Key": API_KEY},
        json={
            "task_id": f"task_{int(time.time())}",
            "task_description": description,
            "agents_count": num_agents
        }
    )
    response.raise_for_status()
    
    result = response.json()
    print(f"Task completed in {result['reasoning_time_ms']}ms")
    print(f"Consensus: {result['consensus']['majority_view']}")
    print(f"Confidence: {result['consensus']['confidence']:.2%}")
    
    return result

# Use it
result = reason_with_agents("Analyze our Q4 sales performance")
```

### Workflow 2: Multi-turn Conversation

```python
def chat_with_agent(agent_id, messages):
    for msg in messages:
        response = requests.post(
            f"{API_URL}/chat",
            headers={"X-API-Key": API_KEY},
            params={"agent_id": agent_id, "message": msg}
        )
        response.raise_for_status()
        
        result = response.json()
        print(f"Agent: {result['message']}\n")

# Use it
chat_with_agent("agent_1", [
    "What patterns did you find?",
    "What are the top risks?",
    "Recommend next steps"
])
```

### Workflow 3: Monitor System Health

```python
def monitor_health():
    response = requests.get(
        f"{API_URL}/health",
        headers={"X-API-Key": API_KEY}
    )
    response.raise_for_status()
    
    health = response.json()
    
    if health["status"] != "healthy":
        print("⚠️  System unhealthy!")
        for svc, status in health["services"].items():
            print(f"  {svc}: {status}")
    else:
        print("✓ System healthy")
        print(f"  Uptime: {health['uptime_seconds']}s")

monitor_health()
```

---

## Support

For API issues:
- Check error details in response
- Review logs: `docker-compose logs -f social-moe-gateway`
- View traces in Jaeger: http://localhost:16686
- Email: api-support@example.com
