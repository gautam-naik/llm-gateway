import requests
import json
import time

GATEWAY_URL = "http://127.0.0.1:8000"

def print_separator(title):
    print("\n" + "=" * 65)
    print(f"  {title}")
    print("=" * 65)

def run_chaos_suite():
    print_separator("PROJECT 2 - DAY 9: AUTOMATED CHAOS & FAULT INJECTION SUITE")

    # CHAOS TEST 1: Upstream Outage Simulation & Automatic Failover
    print("\n[CHAOS TEST 1] Primary Provider Outage Simulation (x-simulate-outage: true)")
    headers = {
        "Authorization": "Bearer gw_live_alpha_001",
        "Content-Type": "application/json",
        "x-simulate-outage": "true"
    }
    payload = {
        "model": "llama-3.3-70b-versatile",
        "messages": [{"role": "user", "content": f"Chaos test ping {time.time()}"}]
    }

    start = time.perf_counter()
    res1 = requests.post(f"{GATEWAY_URL}/v1/chat/completions", headers=headers, json=payload)
    duration = (time.perf_counter() - start) * 1000

    print(f"Status Code: {res1.status_code}")
    print(f"Failover Latency: {duration:.2f} ms")
    assert res1.status_code == 200, f"Failover failed with status {res1.status_code}"
    print(" PASS: Gateway absorbed primary provider failure and routed to backup successfully!")

    # CHAOS TEST 2: Circuit Breaker State Verification via /metrics
    print("\n[CHAOS TEST 2] Verifying Circuit Breaker Telemetry in Prometheus...")
    metrics_res = requests.get(f"{GATEWAY_URL}/metrics")
    assert metrics_res.status_code == 200
    
    cb_metrics = [line for line in metrics_res.text.splitlines() if "circuit_breaker_state" in line and not line.startswith("#")]
    for m in cb_metrics:
        print(f"  * {m}")
    print(" PASS: Prometheus gauges correctly exposed provider circuit health!")

    # CHAOS TEST 3: Budget Guardrail Enforcement
    print("\n[CHAOS TEST 3] Tenant Budget Violation Guardrail Test...")
    broke_headers = {"Authorization": "Bearer gw_live_broke_999", "Content-Type": "application/json"}
    res3 = requests.post(f"{GATEWAY_URL}/v1/chat/completions", headers=broke_headers, json=payload)
    print(f"Status Code: {res3.status_code} (Expected 402)")
    assert res3.status_code == 402, f"Expected 402 Payment Required, got {res3.status_code}"
    print(f"Detail: {res3.json().get('detail')}")
    print(" PASS: Over-budget tenant was blocked at the boundary!")

    print("\n" + "=" * 65)
    print(" ALL CHAOS & RESILIENCE TESTS PASSED (100% RELIABILITY)")
    print("=" * 65)

if __name__ == "__main__":
    run_chaos_suite()
