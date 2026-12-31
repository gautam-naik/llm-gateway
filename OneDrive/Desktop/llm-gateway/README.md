# Enterprise Multi-Provider LLM Gateway & Proxy

[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688.svg?logo=fastapi)](https://fastapi.tiangolo.com)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB.svg?logo=python)](https://python.org)
[![Redis](https://img.shields.io/badge/Upstash%20Redis-Sliding%20Window%20%2B%20Cache-DC382D.svg?logo=redis)](https://upstash.com)
[![Prometheus](https://img.shields.io/badge/Observability-Prometheus%20Metrics-E6522C.svg?logo=prometheus)](https://prometheus.io)

An enterprise-grade, high-throughput, OpenAI-compatible proxy gateway for Large Language Models. Built to sit between client applications and upstream AI inference providers (Groq, OpenRouter, Google AI Studio) to provide **zero-downtime failover**, **exact prompt caching**, **distributed sliding-window rate limiting**, **multi-tenant billing ledgers**, and **Server-Sent Events (SSE) streaming**.

---

## Architecture Overview
                  Client Request (OpenAI API Format)
                                 ¦
                                 ?
                +---------------------------------+
                ¦  1. Tenant Auth & Spend Check   ¦
                +---------------------------------+
                                 ?
                +---------------------------------+
                ¦  2. Redis Sliding Window Limiter¦
                +---------------------------------+
                                 ?
                +---------------------------------+
                ¦  3. Redis Exact Prompt Cache    ¦ --(HIT)--> Return $0.00 (Sub-50ms)
                +---------------------------------+
                               (MISS)
                                 ?
                +---------------------------------+
                ¦  4. Dynamic Failover Router     ¦
                ¦     (Circuit Breaker Protected) ¦
                +---------------------------------+
                        ¦                 ¦
               (Primary: Groq)    (Backup: OpenRouter/Gemini)
                        ?                 ?
                +---------------------------------+
                ¦  5. Asynchronous Usage Ledger   ¦ --> PostgreSQL / Supabase
                +---------------------------------+
                                 ?
                +---------------------------------+
                ¦  6. Prometheus Metrics Stream   ¦ --> /metrics (Grafana)
                +---------------------------------+
---

## Key Features & Production Capabilities

### 1. 100% OpenAI Drop-In Compatibility
Switch any existing OpenAI codebase to this gateway by changing one line:
```python
from openai import OpenAI

client = OpenAI(
    base_url="http://localhost:8000/v1",
    api_key="gw_live_alpha_001"
)

response = client.chat.completions.create(
    model="llama-3.3-70b-versatile",
    messages=[{"role": "user", "content": "Explain circuit breakers."}]
)
print(response.choices[0].message.content)
2. High-Reliability Circuit Breakers & Failover
Automated state machine: CLOSED -> OPEN -> HALF_OPEN.
Automatically absorbs upstream rate limits (HTTP 429) or outages (HTTP 5xx) by failing over to secondary providers without client-side retries.

3. Distributed Redis Exact Caching
Generates SHA-256 hashes of (model + messages + temperature).
Eliminates redundant LLM API costs and slashes repeat inference latency from >13,000ms to <250ms.

4. Sliding-Window Rate Limiting
Keyed per tenant using Redis Sorted Sets (ZADD, ZREMRANGEBYSCORE, ZCARD).
Returns standardized RFC headers: x-ratelimit-remaining-requests and Retry-After.

5. Multi-Tenancy & Financial Budget Guardrails
Issues virtual API keys (gw_live_...) with tiered budgets (free, pro, enterprise).
Hard spending limits reject over-budget tenants at the edge (402 Payment Required) before incurring downstream costs.
Asynchronous database ledger writes ensure zero latency penalty on the critical path.

6. Full SSE Token Streaming
Real-time token delivery via Server-Sent Events (text/event-stream).
Includes Time To First Token (TTFT) telemetry tracking.

7. Cloud-Native Prometheus Observability
Standard /metrics endpoint for Grafana dashboards.
Tracks request rates, token consumption counters, USD cost accumulation, and latency histograms.
Concurrency & Benchmark Results
Under asynchronous load testing (10 concurrent workers, 40 batch requests):

Availability: 100% (Zero 500 server errors).
Budget Cutoff Latency: 170.57 ms (Instant edge rejection for exhausted budgets).
Throughput: Handled concurrent streaming, rate limiting, and caching without socket leaks.

Local Development & Quickstart

# 1. Clone repository
git clone https://github.com/gautam-naik/llm-gateway.git
cd llm-gateway

# 2. Setup Virtual Environment
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 3. Configure .env
# Set GATEWAY_API_KEY, GROQ_API_KEY, GEMINI_API_KEY, REDIS_URL, DATABASE_URL

# 4. Initialize Database
python init_db.py

# 5. Start Server
uvicorn app.main:app --reload --port 8000

Docker Deployment

# Build Docker Image
docker build -t llm-gateway:v2.0 .

# Run Container
docker run -p 8000:8000 --env-file .env llm-gateway:v2.0
