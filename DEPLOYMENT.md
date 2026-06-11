# Deployment Guide for Social-MoE

## Overview

This guide provides step-by-step instructions for deploying Social-MoE to production using Kubernetes. It covers infrastructure setup, configuration, scaling, and monitoring.

---

## Prerequisites

- **Kubernetes cluster** (EKS, GKE, or AKS)
  - Minimum: 3 nodes (2 CPU, 4GB RAM each)
  - Recommended: 5 nodes with at least 1 GPU node
- **kubectl** configured to access cluster
- **Docker** for building images
- **gcloud** or **aws** CLI for cloud resources
- **Helm** (optional, for package management)
- **PostgreSQL** 13+ (managed or self-hosted)
- **Redis** 7+ (managed or self-hosted)

---

## 1. Infrastructure Setup

### 1.1 Create Kubernetes Namespace

```bash
kubectl create namespace social-moe
kubectl config set-context --current --namespace=social-moe
```

### 1.2 Create Storage Classes (Optional)

For persistent volumes:

```bash
kubectl apply -f - <<EOF
apiVersion: storage.k8s.io/v1
kind: StorageClass
metadata:
  name: social-moe-storage
provisioner: ebs.csi.aws.com  # For EKS
parameters:
  type: gp3
  iops: "3000"
  throughput: "125"
  encrypted: "true"
EOF
```

### 1.3 Install Operators (Optional)

For Prometheus and other components:

```bash
# Install Prometheus Operator
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
helm install prometheus prometheus-community/kube-prometheus-stack \
  --namespace social-moe \
  --values infra/monitoring/prometheus-values.yaml
```

---

## 2. External Services Setup

### 2.1 PostgreSQL Database

**Option A: AWS RDS**

```bash
aws rds create-db-instance \
  --db-instance-identifier social-moe-db \
  --db-instance-class db.t3.medium \
  --engine postgres \
  --master-username social_moe \
  --master-user-password $(openssl rand -base64 32) \
  --allocated-storage 100 \
  --storage-type gp3 \
  --multi-az
```

**Option B: Self-hosted in K8s**

```bash
helm repo add bitnami https://charts.bitnami.com/bitnami
helm install postgres bitnami/postgresql \
  --namespace social-moe \
  --set auth.postgresPassword=$(openssl rand -base64 32) \
  --set auth.database=social_moe \
  --set primary.persistence.size=100Gi
```

### 2.2 Redis Cache

**Option A: AWS ElastiCache**

```bash
aws elasticache create-cache-cluster \
  --cache-cluster-id social-moe-redis \
  --cache-node-type cache.t3.medium \
  --engine redis \
  --num-cache-nodes 1 \
  --automatic-failover-enabled
```

**Option B: Self-hosted in K8s**

```bash
helm install redis bitnami/redis \
  --namespace social-moe \
  --set auth.password=$(openssl rand -base64 32) \
  --set replica.replicaCount=2 \
  --set master.persistence.size=50Gi
```

### 2.3 S3 Bucket

```bash
aws s3 mb s3://social-moe-artifacts-$(aws sts get-caller-identity --query Account --output text) \
  --region us-east-1

# Enable versioning
aws s3api put-bucket-versioning \
  --bucket social-moe-artifacts-$(aws sts get-caller-identity --query Account --output text) \
  --versioning-configuration Status=Enabled

# Enable encryption
aws s3api put-bucket-encryption \
  --bucket social-moe-artifacts-$(aws sts get-caller-identity --query Account --output text) \
  --server-side-encryption-configuration '{
    "Rules": [{
      "ApplyServerSideEncryptionByDefault": {
        "SSEAlgorithm": "AES256"
      }
    }]
  }'
```

---

## 3. Secrets Management

### 3.1 Create Kubernetes Secrets

```bash
# Create secret for API keys
kubectl create secret generic social-moe-api-keys \
  --from-literal=api-key=$(openssl rand -hex 32) \
  --from-literal=secret-key=$(openssl rand -base64 32) \
  --namespace=social-moe

# Create secret for database
kubectl create secret generic social-moe-db \
  --from-literal=host=<your-rds-endpoint> \
  --from-literal=port=5432 \
  --from-literal=user=social_moe \
  --from-literal=password=<generated-password> \
  --namespace=social-moe

# Create secret for S3
kubectl create secret generic social-moe-s3 \
  --from-literal=access-key=<your-aws-access-key> \
  --from-literal=secret-key=<your-aws-secret-key> \
  --from-literal=bucket=social-moe-artifacts-<account-id> \
  --namespace=social-moe

# Create secret for Redis
kubectl create secret generic social-moe-redis \
  --from-literal=host=<your-redis-endpoint> \
  --from-literal=port=6379 \
  --from-literal=password=<generated-password> \
  --namespace=social-moe
```

### 3.2 Update Secrets Configuration

Edit `infra/k8s/secrets.yaml`:

```yaml
apiVersion: v1
kind: Secret
metadata:
  name: social-moe-secrets
  namespace: social-moe
type: Opaque
stringData:
  DB_HOST: "your-rds-endpoint"
  DB_USER: "social_moe"
  DB_PASSWORD: "your-password"
  S3_ACCESS_KEY: "your-access-key"
  S3_SECRET_KEY: "your-secret-key"
  REDIS_HOST: "your-redis-endpoint"
  JAEGER_HOST: "jaeger.social-moe.svc.cluster.local"
```

---

## 4. Configuration

### 4.1 Update ConfigMap

Edit `infra/k8s/configmap.yaml`:

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: social-moe-config
  namespace: social-moe
data:
  ENV: "production"
  LOG_LEVEL: "INFO"
  NUM_EXPERTS: "4"
  MAX_AGENTS: "512"
  RATE_LIMIT_PER_MINUTE: "20"
  RAY_NUM_WORKERS: "2"
  ENABLE_TRACING: "true"
  JAEGER_SAMPLER_TYPE: "const"
  JAEGER_SAMPLER_PARAM: "1"
```

### 4.2 Deploy ConfigMap and Secrets

```bash
kubectl apply -f infra/k8s/configmap.yaml
kubectl apply -f infra/k8s/secrets.yaml
```

---

## 5. Deploy Services

### 5.1 Build and Push Docker Images

```bash
# Set registry
REGISTRY=gcr.io/your-project
TAG=latest

# Build gateway image
docker build -f docker/gateway.Dockerfile -t $REGISTRY/social-moe-gateway:$TAG .
docker push $REGISTRY/social-moe-gateway:$TAG

# Build worker image
docker build -f docker/worker.Dockerfile -t $REGISTRY/social-moe-worker:$TAG .
docker push $REGISTRY/social-moe-worker:$TAG
```

### 5.2 Update Deployment Manifests

Edit deployments to use your image registry:

```yaml
# In infra/k8s/gateway/deployment.yaml
image: gcr.io/your-project/social-moe-gateway:latest

# In infra/k8s/ray/cluster.yaml
image: gcr.io/your-project/social-moe-worker:latest
```

### 5.3 Deploy Observability Stack

```bash
# Deploy Jaeger
kubectl apply -f - <<EOF
apiVersion: v1
kind: Namespace
metadata:
  name: observability
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: jaeger
  namespace: observability
spec:
  replicas: 1
  selector:
    matchLabels:
      app: jaeger
  template:
    metadata:
      labels:
        app: jaeger
    spec:
      containers:
      - name: jaeger
        image: jaegertracing/all-in-one:latest
        ports:
        - containerPort: 6831
          protocol: UDP
        - containerPort: 16686
        env:
        - name: COLLECTOR_OTLP_ENABLED
          value: "true"
        resources:
          requests:
            cpu: 250m
            memory: 512Mi
          limits:
            cpu: 500m
            memory: 1Gi
EOF

# Deploy Prometheus
kubectl apply -f infra/monitoring/prometheus.yaml

# Deploy Grafana
kubectl apply -f infra/monitoring/grafana.yaml
```

### 5.4 Deploy Gateway

```bash
kubectl apply -f infra/k8s/gateway/deployment.yaml
kubectl apply -f infra/k8s/gateway/service.yaml
kubectl apply -f infra/k8s/gateway/hpa.yaml

# Verify deployment
kubectl rollout status deployment/social-moe-gateway
kubectl get pods -l app=social-moe-gateway
```

### 5.5 Deploy Ray Cluster

```bash
kubectl apply -f infra/k8s/ray/cluster.yaml

# Verify Ray cluster
kubectl get pods -l app.kubernetes.io/name=kuberay-cluster
```

### 5.6 Deploy Airflow (for model promotion)

```bash
helm install airflow apache-airflow/airflow \
  --namespace social-moe \
  --values infra/orchestration/airflow-values.yaml

# Create DAGs secret
kubectl create secret generic airflow-dags \
  --from-file=airflow/dags/ \
  --namespace=social-moe
```

---

## 6. Networking

### 6.1 Configure Ingress

```yaml
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: social-moe-ingress
  namespace: social-moe
  annotations:
    kubernetes.io/ingress.class: nginx
    cert-manager.io/cluster-issuer: letsencrypt-prod
spec:
  tls:
  - hosts:
    - api.social-moe.example.com
    secretName: social-moe-tls
  rules:
  - host: api.social-moe.example.com
    http:
      paths:
      - path: /
        pathType: Prefix
        backend:
          service:
            name: social-moe-gateway
            port:
              number: 8000
```

### 6.2 Setup cert-manager (Optional)

```bash
helm repo add jetstack https://charts.jetstack.io
helm install cert-manager jetstack/cert-manager \
  --namespace cert-manager \
  --create-namespace \
  --set installCRDs=true

# Create ClusterIssuer for Let's Encrypt
kubectl apply -f - <<EOF
apiVersion: cert-manager.io/v1
kind: ClusterIssuer
metadata:
  name: letsencrypt-prod
spec:
  acme:
    server: https://acme-v02.api.letsencrypt.org/directory
    email: ops@example.com
    privateKeySecretRef:
      name: letsencrypt-prod
    solvers:
    - http01:
        ingress:
          class: nginx
EOF
```

---

## 7. Post-Deployment

### 7.1 Run Database Migrations

```bash
# Port-forward to gateway pod
kubectl port-forward svc/social-moe-gateway 8000:8000

# Run migrations
alembic upgrade head
```

### 7.2 Verify Services

```bash
# Check health
curl -X GET http://localhost:8000/health \
  -H "X-API-Key: your-api-key"

# Check metrics
curl http://localhost:8000/metrics \
  -H "X-API-Key: your-api-key"

# View logs
kubectl logs -f deployment/social-moe-gateway
kubectl logs -f deployment/social-moe-worker-0
```

### 7.3 Run Smoke Tests

```bash
# Send test reasoning request
curl -X POST http://localhost:8000/reason \
  -H "X-API-Key: your-api-key" \
  -H "Content-Type: application/json" \
  -d '{
    "task_id": "smoke-test-001",
    "task_description": "Test system is operational",
    "agents_count": 5
  }'
```

---

## 8. Scaling Configuration

### 8.1 Gateway Scaling

```yaml
# Edit HPA
kubectl patch hpa social-moe-gateway-hpa \
  -p '{"spec":{"minReplicas":3,"maxReplicas":8}}'
```

### 8.2 Ray Worker Scaling

```yaml
# Ray will auto-scale based on queue depth
# Configure via ConfigMap:
kubectl patch configmap social-moe-config \
  --type merge \
  -p '{"data":{"RAY_MAX_TASKS":"200"}}'
```

---

## 9. Monitoring & Alerting

### 9.1 Access Dashboards

```bash
# Grafana
kubectl port-forward svc/grafana 3000:80 --namespace observability

# Prometheus
kubectl port-forward svc/prometheus 9090:9090 --namespace observability

# Jaeger
kubectl port-forward svc/jaeger 16686:16686 --namespace observability

# MLflow
kubectl port-forward svc/mlflow 5001:5000
```

### 9.2 Configure Alerts

```yaml
# Example alert rule
kubectl apply -f - <<EOF
apiVersion: monitoring.coreos.com/v1
kind: PrometheusRule
metadata:
  name: social-moe-alerts
  namespace: social-moe
spec:
  groups:
  - name: social-moe
    interval: 30s
    rules:
    - alert: HighErrorRate
      expr: |
        (sum(rate(http_requests_total{status=~"5.."}[5m])) /
         sum(rate(http_requests_total[5m]))) > 0.05
      for: 5m
      annotations:
        summary: High error rate detected
EOF
```

---

## 10. Backup & Recovery

### 10.1 PostgreSQL Backup

```bash
# Create backup
pg_dump -h <rds-endpoint> -U social_moe social_moe > backup.sql

# Restore backup
psql -h <new-rds-endpoint> -U social_moe social_moe < backup.sql
```

### 10.2 Redis Backup

```bash
# Create backup
redis-cli -h <redis-endpoint> BGSAVE

# Restore backup
# Copy dump.rdb to target Redis instance
```

---

## 11. Troubleshooting

### Pod not starting

```bash
# Check pod status
kubectl describe pod <pod-name>

# Check logs
kubectl logs <pod-name>
kubectl logs <pod-name> --previous
```

### High latency

```bash
# Check metrics
kubectl exec -it <pod-name> -- curl http://localhost:8000/metrics

# Check Ray queue
kubectl exec -it <pod-name> -- ray status
```

### Out of memory

```bash
# Increase pod memory limits
kubectl set resources deployment social-moe-gateway \
  --limits=memory=2Gi \
  --requests=memory=1Gi
```

---

## 12. Production Checklist

- [ ] Database backed up and tested
- [ ] Redis cluster configured with replication
- [ ] S3 buckets created with versioning and encryption
- [ ] API keys generated and stored securely
- [ ] TLS certificates configured
- [ ] Monitoring dashboards created
- [ ] Alert rules configured
- [ ] Backup and restore procedures tested
- [ ] Rate limiting configured appropriately
- [ ] PII scrubbing enabled
- [ ] Logging aggregated (ELK, CloudWatch, etc.)
- [ ] Security policies reviewed
- [ ] Load testing performed
- [ ] Disaster recovery plan documented
- [ ] On-call rotation established

---

## Support

For issues or questions:
1. Check logs: `kubectl logs -f deployment/social-moe-gateway`
2. Review metrics in Grafana
3. Check traces in Jaeger
4. Contact: ops@example.com
