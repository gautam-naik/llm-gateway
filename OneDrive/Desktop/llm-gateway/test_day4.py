import httpx
import time

BASE = "http://localhost:8000"
HEADERS = {"Authorization": "Bearer my-secret-password-210206"}

print("==================================================")
print("  PROJECT 2 - DAY 4: REDIS EXACT PROMPT CACHING   ")
print("==================================================")

# 1. Health check with Cache
res = httpx.get(f"{BASE}/health")
print("\n[TEST 1] Gateway Health & Cache Status:")
print(res.json())

test_payload = {
    "model": "groq/openai/gpt-oss-20b",
    "messages": [{"role": "user", "content": "What is the capital of France? Answer in 1 word."}],
    "temperature": 0.7
}

# 2. Call 1: Cache Miss (Cold)
print("\n[TEST 2] Call 1 - Cache MISS (Cold Query to Cloud LLM):")
t0 = time.perf_counter()
res1 = httpx.post(f"{BASE}/v1/chat/completions", headers=HEADERS, json=test_payload, timeout=30.0)
cold_time_ms = int((time.perf_counter() - t0) * 1000)

if res1.status_code == 200:
    data1 = res1.json()
    meta1 = data1["_gateway_telemetry"]
    print(f"Status: {res1.status_code}")
    print(f"Reply: {data1['choices'][0]['message']['content'].strip()}")
    print(f"Cache Hit: {meta1['routing']['cache_hit']}")
    print(f"Total Client Latency: {cold_time_ms} ms (LLM Inference: {meta1['latency_ms']} ms)")
else:
    print("Call 1 Failed:", res1.text)

# 3. Call 2: Cache Hit (Warm)
print("\n[TEST 3] Call 2 - Cache HIT (Instant Response from Redis):")
t0 = time.perf_counter()
res2 = httpx.post(f"{BASE}/v1/chat/completions", headers=HEADERS, json=test_payload, timeout=30.0)
warm_time_ms = int((time.perf_counter() - t0) * 1000)

if res2.status_code == 200:
    data2 = res2.json()
    meta2 = data2["_gateway_telemetry"]
    print(f"Status: {res2.status_code}")
    print(f"Reply: {data2['choices'][0]['message']['content'].strip()}")
    print(f"Cache Hit: {meta2['routing']['cache_hit']}")
    print(f"Cache Type: {meta2['routing'].get('cache_type')}")
    print(f"Total Client Latency: {warm_time_ms} ms (Redis Lookup: {meta2['routing'].get('lookup_latency_ms')} ms)")
    
    if cold_time_ms > 0:
        speedup = round(cold_time_ms / max(warm_time_ms, 1), 1)
        print(f"\n?? LATENCY SPEEDUP: {speedup}x FASTER via Redis Cache!")
else:
    print("Call 2 Failed:", res2.text)
