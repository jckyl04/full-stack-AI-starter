# Scaling the AI Worker Independently of the Gateway

## Problem

The AI Worker is CPU-bound (ONNX inference) and the bottleneck under load. The Gateway is I/O-bound (DB writes, HTTP fan-out) and scales differently. These two concerns must scale independently.

## Current Architecture

The Gateway and AI Worker are separate Docker containers communicating over HTTP. There is no shared state between them — the Gateway owns all DB writes, and the AI Worker is stateless (it receives an image, returns a result, remembers nothing). This means adding more AI Worker replicas requires zero Gateway changes.

---

## Horizontal Scaling on docker-compose (Development / Small Scale)

For a single-machine deployment, add more AI Worker replicas:

```bash
docker-compose up --scale ai_worker=3
```

Add a load balancer in front of the replicas. The Gateway's `AI_WORKER_URL` should point to the balancer:

```yaml
# docker-compose.override.yml
services:
  nginx:
    image: nginx:alpine
    volumes:
      - ./nginx.conf:/etc/nginx/nginx.conf:ro
    ports:
      - "8001:8001"
    depends_on:
      - ai_worker

  gateway:
    environment:
      AI_WORKER_URL: http://nginx:8001
```

`nginx.conf` (least-connections balancing across replicas):
```nginx
upstream ai_workers {
    least_conn;
    server ai_worker_1:8001;
    server ai_worker_2:8001;
    server ai_worker_3:8001;
}
server {
    listen 8001;
    location / { proxy_pass http://ai_workers; }
}
```

Each replica loads its own copy of the ONNX model. Because the model is read-only after export, all replicas can safely share the same `model_cache` volume (read-only mounts after the first replica completes the export).

---

## Horizontal Scaling on Kubernetes (Production)

### Deployment

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: ai-worker
spec:
  replicas: 3              # start with 3; HPA adjusts this
  selector:
    matchLabels: { app: ai-worker }
  template:
    spec:
      containers:
      - name: ai-worker
        image: heartstamp/ai-worker:latest
        ports:
        - containerPort: 8001
        readinessProbe:
          httpGet: { path: /health, port: 8001 }
          initialDelaySeconds: 90   # allow ONNX export on first pod
          periodSeconds: 10
          failureThreshold: 20
        resources:
          requests: { cpu: "1", memory: "1Gi" }
          limits:   { cpu: "2", memory: "2Gi" }
        volumeMounts:
        - name: model-cache
          mountPath: /app/model_cache
      volumes:
      - name: model-cache
        persistentVolumeClaim:
          claimName: model-cache-pvc   # ReadWriteMany (e.g. NFS or EFS)
```

### Horizontal Pod Autoscaler (CPU-based)

```yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: ai-worker-hpa
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: ai-worker
  minReplicas: 1
  maxReplicas: 10
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 60   # scale up when CPU > 60%
```

The Gateway deployment remains unchanged — it points to the `ai-worker` Kubernetes Service which load-balances across all healthy replicas automatically.

---

## Model Cache Strategy at Scale

On first startup, one pod exports the ONNX model to the shared PVC (`ReadWriteMany`). Subsequent pods find the cached models and skip the export (guarded by a file-existence check in `clip_service.py`). Use an `initContainer` or a separate `Job` to pre-warm the cache before scaling up the main replicas:

```yaml
initContainers:
- name: model-warmer
  image: heartstamp/ai-worker:latest
  command: ["python", "-c", "from app.services.clip_service import _load_sync; from app.config import settings; _load_sync(settings.clip_model_id, settings.model_cache_dir, settings.zero_shot_labels)"]
  volumeMounts:
  - name: model-cache
    mountPath: /app/model_cache
```

---

## Future: Queue-Based Decoupling

For very high throughput or bursty loads, replace the direct HTTP call from Gateway to AI Worker with a message queue (Redis Streams or RabbitMQ):

```
Gateway → Redis Stream → AI Worker (consumer group, N workers)
                           ↓
                       Gateway polls DB for result
```

This removes HTTP timeouts from the critical path entirely and allows the AI Worker pool to drain a backlog at its own pace. The Gateway's `BackgroundTask` becomes a producer; each AI Worker replica is an independent consumer. The rest of the system (DB schema, frontend polling, health checks) is unchanged.
