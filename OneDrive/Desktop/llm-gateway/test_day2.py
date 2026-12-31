import httpx

BASE = "http://localhost:8000"
HEADERS = {"Authorization": "Bearer my-secret-password-210206"}

def test(model: str):
    print(f"\n--- Testing {model} ---")
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": "Say hello in 3 words"}]
    }
    try:
        r = httpx.post(f"{BASE}/v1/chat/completions", headers=HEADERS, json=payload, timeout=30.0)
        print("Status:", r.status_code)
        if r.status_code == 200:
            data = r.json()
            print("Reply:", data["choices"][0]["message"]["content"].strip())
            print("Telemetry:", data.get("_gateway_telemetry"))
        else:
            print("Error:", r.text)
    except Exception as e:
        print("Exception:", e)

if __name__ == "__main__":
    # Health first
    try:
        h = httpx.get(f"{BASE}/health")
        print("Health:", h.status_code, h.json())
    except Exception as e:
        print("Health failed:", e)

    test("groq/openai/gpt-oss-20b")
    test("gemini/gemini-2.0-flash")