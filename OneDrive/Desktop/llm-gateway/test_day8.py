import requests
import json
import time

GATEWAY_URL = "http://127.0.0.1:8000"

def print_separator(title):
    print("\n" + "=" * 65)
    print(f"  {title}")
    print("=" * 65)

def test_prometheus_observability():
    print_separator("PROJECT 2 - DAY 8: PROMETHEUS METRICS & OBSERVABILITY TEST")

    headers = {
        "Authorization": "Bearer gw_live_alpha_001",
        "Content-Type": "application/json"
    }

    # 1. Trigger fresh inference (MISS)
    print("\n[STEP 1] Generating Live Traffic (Prompt 1 -> Cache MISS)...")
    payload1 = {
        "model": "llama-3.3-70b-versatile",
        "messages": [{"role": "user", "content": f"Explain observability in one short sentence. Nonce: {time.time()}"}]
    }
    res1 = requests.post(f"{GATEWAY_URL}/v1/chat/completions", headers=headers, json=payload1)
    print(f"Request 1 Status: {res1.status_code}")

    # 2. Trigger exact repeated inference (HIT)
    print("\n[STEP 2] Generating Cache HIT Traffic (Prompt 1 Repeated)...")
    res2 = requests.post(f"{GATEWAY_URL}/v1/chat/completions", headers=headers, json=payload1)
    print(f"Request 2 Status (Cached): {res2.status_code}")

    # 3. Query /metrics endpoint
    print("\n[STEP 3] Scraping Prometheus Metrics from GET /metrics...")
    metrics_res = requests.get(f"{GATEWAY_URL}/metrics")
    print(f"Metrics Scrape Status: {metrics_res.status_code}")
    print(f"Content-Type: {metrics_res.headers.get('content-type')}")

    metrics_text = metrics_res.text
    print("\n--- SAMPLE SCRAPED PROMETHEUS METRICS ---")
    for line in metrics_text.splitlines():
        if line.startswith("llm_gateway_") and not line.startswith("llm_gateway_request_latency_seconds_bucket"):
            print(f"  {line}")

    # Assertions
    assert "llm_gateway_requests_total" in metrics_text, "Missing requests_total metric"
    assert "llm_gateway_tokens_total" in metrics_text, "Missing tokens_total metric"
    assert "llm_gateway_cost_usd_total" in metrics_text, "Missing cost_usd_total metric"
    assert "llm_gateway_circuit_breaker_state" in metrics_text, "Missing circuit_breaker_state metric"

    print("\n SUCCESS! All Prometheus metric vectors, counters, and gauges verified.")

if __name__ == "__main__":
    test_prometheus_observability()
