import httpx
import time

BASE = "http://localhost:8000"
HEADERS = {"Authorization": "Bearer my-secret-password-210206"}

print("==================================================")
print("  PROJECT 2 - DAY 3: FAILOVER & CIRCUIT BREAKER   ")
print("==================================================")

# 1. Health & Circuits Check
res = httpx.get(f"{BASE}/health")
print("\n[TEST 1] Gateway Health & Circuit States:")
print(res.json())

# 2. Normal Request to Groq
print("\n[TEST 2] Normal Request to Primary (Groq):")
payload = {
    "model": "groq/openai/gpt-oss-20b",
    "messages": [{"role": "user", "content": "Say hello in 3 words"}]
}
res = httpx.post(f"{BASE}/v1/chat/completions", headers=HEADERS, json=payload, timeout=30.0)
print(f"Status: {res.status_code}")
if res.status_code == 200:
    data = res.json()
    print("  Provider used:", data["_gateway_telemetry"]["provider"])
    print("  Failover occurred:", data["_gateway_telemetry"]["failover"]["failover_occurred"])
    print("  Latency:", data["_gateway_telemetry"]["latency_ms"], "ms")

# 3. Automatic Failover Test (Simulating Groq Outage)
print("\n[TEST 3] Simulating Groq Outage with Chaos Header:")
chaos_headers = {
    "Authorization": "Bearer my-secret-password-210206",
    "x-simulate-outage": "true"
}

failover_payload = {
    "model": "groq/openai/gpt-oss-20b",
    "messages": [{"role": "user", "content": "What is 2 + 2? Answer in 1 word."}]
}

res = httpx.post(f"{BASE}/v1/chat/completions", headers=chaos_headers, json=failover_payload, timeout=30.0)
print(f"Status: {res.status_code}")
if res.status_code == 200:
    data = res.json()
    telemetry = data["_gateway_telemetry"]
    print("  >>> AUTOMATIC FAILOVER SUCCESSFUL! <<<")
    print("  Original Requested Model:", failover_payload["model"])
    print("  Active Provider Returned:", telemetry["provider"])
    print("  Failover Details:", telemetry["failover"])
    print("  Response Content:", data["choices"][0]["message"]["content"].strip()[:80], "...")
else:
    print("  Failed:", res.text)
