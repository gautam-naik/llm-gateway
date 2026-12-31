import httpx
import json
import time
import sys

BASE = "http://localhost:8000"
HEADERS = {"Authorization": "Bearer my-secret-password-210206"}

print("==========================================================")
print("  PROJECT 2 - DAY 6: SERVER-SENT EVENTS (SSE) STREAMING   ")
print("==========================================================")

payload = {
    "model": "groq/openai/gpt-oss-20b",
    "messages": [
        {"role": "user", "content": "Write a 3-line poem about fast computer chips."}
    ],
    "stream": True,
    "temperature": 0.7
}

print("\nConnecting to Gateway with stream: True...")
start_time = time.perf_counter()
first_token_time = None
token_count = 0

with httpx.Client(timeout=30.0) as client:
    with client.stream("POST", f"{BASE}/v1/chat/completions", headers=HEADERS, json=payload) as response:
        print(f"Connection Status: {response.status_code}")
        print(f"Content-Type: {response.headers.get('content-type')}")
        print("\n--- STREAMING OUTPUT (WATCH TOKENS ARRIVE IN REAL-TIME) ---")
        
        for line in response.iter_lines():
            if not line:
                continue
            
            # SSE Protocol: lines start with "data: "
            if line.startswith("data: "):
                data_str = line[6:].strip()
                
                # Check for termination token
                if data_str == "[DONE]":
                    print("\n\n--- [DONE] SIGNAL RECEIVED: STREAM FINISHED ---")
                    break
                
                try:
                    chunk = json.loads(data_str)
                    choices = chunk.get("choices", [])
                    if choices:
                        delta = choices[0].get("delta", {})
                        content = delta.get("content", "")
                        if content:
                            if first_token_time is None:
                                first_token_time = time.perf_counter()
                            token_count += 1
                            # Print immediately to terminal without waiting for newline
                            sys.stdout.write(content)
                            sys.stdout.flush()
                except Exception:
                    pass

total_time = time.perf_counter() - start_time
ttft_ms = int((first_token_time - start_time) * 1000) if first_token_time else 0

print(f"\n? STREAMING TELEMETRY:")
print(f"  Time To First Token (TTFT): {ttft_ms} ms (Near Instant!)")
print(f"  Total Duration: {round(total_time, 2)} s")
print(f"  Tokens Streamed: ~{token_count}")
