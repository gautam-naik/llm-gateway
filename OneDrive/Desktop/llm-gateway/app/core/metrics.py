from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST

# 1. Total Requests Counter (labeled by tenant, provider, model, status, cache hit)
REQUESTS_TOTAL = Counter(
    "llm_gateway_requests_total",
    "Total number of requests handled by the LLM gateway",
    ["tenant_id", "provider", "model", "status_code", "is_cached"]
)

# 2. Latency Histogram (tracks P50, P95, P99 response times in seconds)
REQUEST_LATENCY_SECONDS = Histogram(
    "llm_gateway_request_latency_seconds",
    "Latency of LLM requests in seconds",
    ["provider", "model", "is_cached"],
    buckets=[0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 45.0, 60.0]
)

# 3. Token Consumption Counter (prompt vs completion tokens)
TOKENS_TOTAL = Counter(
    "llm_gateway_tokens_total",
    "Total tokens processed by the gateway",
    ["tenant_id", "provider", "model", "type"]  # type: "prompt" or "completion"
)

# 4. Total USD Cost Counter
COST_USD_TOTAL = Counter(
    "llm_gateway_cost_usd_total",
    "Total accumulated cost in USD across all LLM requests",
    ["tenant_id", "provider", "model"]
)

# 5. Circuit Breaker State Gauge (0 = CLOSED / Healthy, 1 = HALF_OPEN / Probing, 2 = OPEN / Outage)
CIRCUIT_BREAKER_STATE = Gauge(
    "llm_gateway_circuit_breaker_state",
    "Current state of upstream provider circuit breakers (0=CLOSED, 1=HALF_OPEN, 2=OPEN)",
    ["provider"]
)

# 6. Active Concurrent In-Flight Requests Gauge
ACTIVE_REQUESTS = Gauge(
    "llm_gateway_active_requests",
    "Number of requests currently in-flight"
)
