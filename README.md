# TrafficScope

**Distributed Load Testing & Traffic Analyzer Platform** built with Django, Celery, Redis, PostgreSQL, Nginx, Docker, Kubernetes, Prometheus, and Grafana.

TrafficScope lets developers dispatch concurrent HTTP load tests against target endpoints, safely block internal network targets (SSRF), cancel active runs mid-flight, and inspect per-second throughput, error rates, and tail latency (`p95`) through a dual-theme web console and Prometheus/Grafana dashboards.

---

## Architecture

```mermaid
flowchart LR
    User["User / Browser"] -->|HTTP :80| Nginx["Nginx Reverse Proxy"]
    Nginx -->|/static/| Static["Static Assets"]
    Nginx -->|"API & Console"| Web["Django + Gunicorn"]
    Web -->|"Save TestRun (UUID)"| DB[("PostgreSQL")]
    Web -->|"on_commit .delay()"| Redis[("Redis Broker & Cancel Store")]
    Redis -->|Pull Task| Worker["Celery Workers (httpx ThreadPool)"]
    Worker -->|"Concurrent HTTP/S"| Target["Target Endpoint"]
    Worker -->|"1s Bucket bulk_create"| DB
    Prom["Prometheus"] -->|"Scrape /metrics"| Web
    Grafana["Grafana"] -->|Query| Prom
```

---

## Key Engineering & DevOps Highlights

- **Asynchronous Control vs. Data Plane:** Django validates input and returns immediately while Celery workers execute concurrent `httpx` load tests in the background. Jobs are dispatched inside `transaction.on_commit(...)` to prevent workers from querying uncommitted `TestRun` rows.
- **1-Second Metric Bucket Aggregation:** Instead of inserting one SQL row per HTTP request (write amplification), workers aggregate latencies per second (`min`, `avg`, `p95`, `max`, `request_count`, `error_count`) and persist all buckets atomically via `bulk_create()` inside `transaction.atomic()`.
- **Two-Stage SSRF Protection & Rate Limiting:**
  - `validate_safe_target_url()` resolves DNS (`socket.getaddrinfo`) and rejects private, loopback (`127.0.0.1`), link-local (`169.254.169.254`), reserved, and multicast IPs at **both** API serialization and Celery execution time (mitigating DNS rebinding), with `follow_redirects=False`.
  - `LaunchTestRateThrottle` throttles `POST /api/tests/` (`10/minute`) to curb abuse while keeping `GET` polling unrestricted.
- **Mid-Run Cancellation:** `POST /api/tests/<uuid>/cancel/` sets a TTL key in Redis; workers poll Redis every 10 completed requests and halt remaining futures via `threading.Event`.
- **Production Containerization & Orchestration:**
  - Multi-stage `Dockerfile` running as non-root `appuser`.
  - 7-service `docker-compose.yml` (`db`, `redis`, `web`, `worker`, `nginx`, `prometheus`, `grafana`) with healthchecks and named volumes.
  - Kubernetes manifests (`k8s/`) with separate `/healthz/` (liveness) and `/readyz/` (readiness) probes, `secretKeyRef`, and `HorizontalPodAutoscaler` (`autoscaling/v2`) scaling Celery pods from `2` to `10` at `70%` CPU.
- **CI Pipeline:** GitHub Actions (`.github/workflows/ci.yml`) runs `ruff`, `pytest`, and `docker build` on every push and pull request to `main`.

---

## Quick Start (Full Docker Stack)

```powershell
# 1. Clone the repository
git clone https://github.com/ajitdangiiiitianwork-rgb/Traffic-Scope.git
cd Traffic-Scope

# 2. Create your local environment file
copy .env.example .env

# 3. Build and launch all 7 services
docker compose up --build -d
```

Once running:
- **TrafficScope Console:** `http://localhost/`
- **System Guide:** `http://localhost/architecture/`
- **Prometheus Targets:** `http://localhost:9090/targets`
- **Grafana:** `http://localhost:3000` *(default login: `admin` / `admin`, add Prometheus data source URL `http://prometheus:9090`)*

---

## Endpoints

| Method | Path | Purpose |
| :--- | :--- | :--- |
| `GET` | `/` | Dual-theme Load & Latency Console |
| `GET` | `/architecture/` | Interactive System Guide & diagrams |
| `GET` | `/healthz/` | Liveness probe (Django process health) |
| `GET` | `/readyz/` | Readiness probe (PostgreSQL + Redis connectivity) |
| `GET` | `/metrics` | Prometheus metrics (`django-prometheus`) |
| `GET` | `/api/tests/` | List recent `TestRun` records |
| `POST` | `/api/tests/` | Validate URL, create `TestRun`, queue Celery task (rate-limited) |
| `GET` | `/api/tests/<uuid>/` | Inspect run status and 1-second `MetricBucket` series |
| `POST` | `/api/tests/<uuid>/cancel/` | Set Redis cancellation flag for an active run |

---

## Local Development & Tests

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt

ruff check core analyzer config
pytest
```
