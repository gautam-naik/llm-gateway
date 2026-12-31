import httpx
import time

BASE = "http://localhost:8000"
HEADERS = {"Authorization": "Bearer my-secret-password-210206"}

print("==========================================================")
print("  PROJECT 2 - DAY 5: DISTRIBUTED TOKEN BUCKET RATE LIMIT  ")
print("==========================================================")

# 1. Health Check
res = httpx.get(f"{BASE}/health")
print("\n[TEST 1] Gateway Health & Rate Limiter Status:")
print(res.json())

# 2. Test Rate Limit Headers on Normal Request
print("\n[TEST 2] Testing Rate Limit Headers:")
payload = {
    "model": "groq/openai/gpt-oss-20b",
    "messages": [{"role": "user", "content": "Say hi"}]
}
res = httpx.post(f"{BASE}/v1/chat/completions", headers=HEADERS, json=payload, timeout=20.0)
print(f"Status: {res.status_code}")
print("Rate Limit Headers returned by Gateway:")
for k, v in res.headers.items():
    if "ratelimit" in k.lower():
        print(f"  {k}: {v}")

# 3. Burst Rate Limit Test (Limit = 3 RPM, Sending 5 Requests)
print("\n[TEST 3] Simulating Rapid Burst Traffic (Setting RPM Limit = 3, Sending 5 requests)...")
burst_headers = {
    "Authorization": "Bearer my-secret-password-210206",
    "x-custom-rpm-limit": "3",  # Enforce tight limit for testing
    "x-bypass-cache": "true"     # Force fresh evaluations
}

for i in range(1, 6):
    req_payload = {
        "model": "groq/openai/gpt-oss-20b",
        "messages": [{"role": "user", "content": f"Test burst #{i}"}]
    }
    t0 = time.perf_counter()
    r = httpx.post(f"{BASE}/v1/chat/completions", headers=burst_headers, json=req_payload, timeout=20.0)
    elapsed_ms = int((time.perf_counter() - t0) * 1000)

    if r.status_code == 200:
        remaining = r.headers.get("x-ratelimit-remaining-requests")
        print(f"  Request #{i} -> Status: 200 OK | Remaining Quota: {remaining} | Latency: {elapsed_ms}ms")
    elif r.status_code == 429:
        retry_after = r.headers.get("retry-after")
        err_msg = r.json().get("error", {}).get("message")
        print(f"  Request #{i} -> ?? Status: 429 BLOCKED! | Retry-After: {retry_after}s | Error: {err_msg}")
    else:
        print(f"  Request #{i} -> Status: {r.status_code} | {r.text}")

print("\n>>> RATE LIMIT TEST FINISHED! <<<")
