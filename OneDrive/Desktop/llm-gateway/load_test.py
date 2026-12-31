import asyncio
import time
import httpx
import statistics

GATEWAY_URL = "http://127.0.0.1:8000"
TOTAL_REQUESTS = 40
CONCURRENT_WORKERS = 10

TENANTS = [
    {"key": "gw_live_alpha_001", "name": "Alpha Enterprise"},
    {"key": "gw_live_alpha_001", "name": "Alpha Enterprise (Repeat/Cache)"},
    {"key": "gw_live_broke_999", "name": "Broke Startup (Over Budget)"}
]

async def send_worker_request(client: httpx.AsyncClient, worker_id: int, req_id: int, results: list):
    tenant = TENANTS[req_id % len(TENANTS)]
    
    # Generate cached prompt every 2nd request to test cache hit performance
    prompt_text = "What is the capital of France?" if req_id % 2 == 0 else f"Tell a random joke #{req_id} Nonce: {time.time()}"

    headers = {
        "Authorization": f"Bearer {tenant['key']}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": "llama-3.3-70b-versatile",
        "messages": [{"role": "user", "content": prompt_text}],
        "temperature": 0.5
    }

    start = time.perf_counter()
    status_code = 0
    try:
        resp = await client.post(
            f"{GATEWAY_URL}/v1/chat/completions",
            headers=headers,
            json=payload,
            timeout=45.0
        )
        status_code = resp.status_code
    except Exception as e:
        status_code = 500
    
    duration_ms = (time.perf_counter() - start) * 1000
    results.append({
        "req_id": req_id,
        "worker_id": worker_id,
        "tenant": tenant["name"],
        "status_code": status_code,
        "latency_ms": duration_ms
    })
    print(f"  [Worker {worker_id:02d} | Req {req_id:02d}] Status: {status_code} | Latency: {duration_ms:7.2f}ms | Tenant: {tenant['name']}")

async def main():
    print("=" * 70)
    print("  PROJECT 2 - DAY 9: ASYNC CONCURRENCY LOAD TEST")
    print(f"  Target: {GATEWAY_URL} | Total Requests: {TOTAL_REQUESTS} | Concurrency: {CONCURRENT_WORKERS}")
    print("=" * 70 + "\n")

    results = []
    start_total = time.perf_counter()

    limits = httpx.Limits(max_connections=CONCURRENT_WORKERS * 2, max_keepalive_connections=CONCURRENT_WORKERS)
    async with httpx.AsyncClient(limits=limits) as client:
        tasks = []
        for i in range(TOTAL_REQUESTS):
            worker_id = i % CONCURRENT_WORKERS
            tasks.append(send_worker_request(client, worker_id, i, results))
        
        await asyncio.gather(*tasks)

    total_time = time.perf_counter() - start_total

    # Analysis
    status_counts = {}
    latencies = [r["latency_ms"] for r in results]
    for r in results:
        status_counts[r["status_code"]] = status_counts.get(r["status_code"], 0) + 1

    print("\n" + "=" * 70)
    print("                    LOAD TEST BENCHMARK RESULTS")
    print("=" * 70)
    print(f"  Total Duration:         {total_time:.2f} seconds")
    print(f"  Throughput (RPS):       {TOTAL_REQUESTS / total_time:.2f} req/s")
    print(f"  Status Breakdown:       {status_counts}")
    print(f"    - 200 OK (Success):   {status_counts.get(200, 0)}")
    print(f"    - 429 (Rate Limited): {status_counts.get(429, 0)}")
    print(f"    - 402 (Budget Cut):   {status_counts.get(402, 0)}")
    print(f"    - 5xx (Errors):       {status_counts.get(500, 0) + status_counts.get(503, 0)}")
    
    if latencies:
        latencies.sort()
        p50 = statistics.median(latencies)
        p95 = latencies[int(len(latencies) * 0.95)]
        p99 = latencies[int(len(latencies) * 0.99)]
        print(f"  Latency Distribution:")
        print(f"    - Min:  {min(latencies):.2f} ms")
        print(f"    - P50:  {p50:.2f} ms")
        print(f"    - P95:  {p95:.2f} ms")
        print(f"    - P99:  {p99:.2f} ms")
        print(f"    - Max:  {max(latencies):.2f} ms")
    print("=" * 70)

if __name__ == "__main__":
    asyncio.run(main())
