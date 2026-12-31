import requests
import json
import time

GATEWAY_URL = "http://127.0.0.1:8000"

def print_separator(title):
    print("\n" + "=" * 65)
    print(f"  {title}")
    print("=" * 65)

def test_multi_tenancy_and_ledger():
    print_separator("PROJECT 2 - DAY 7: MULTI-TENANCY & USAGE LEDGER TEST")

    # TEST 1: Request with Valid Tenant Key (Alpha Enterprise)
    print("\n[TEST 1] Authorized Request with Valid Tenant: Alpha Enterprise ($10 budget)")
    headers = {
        "Authorization": "Bearer gw_live_alpha_001",
        "Content-Type": "application/json"
    }
    payload = {
        "model": "llama-3.3-70b-versatile",
        "messages": [{"role": "user", "content": f"Give a one-sentence quote about discipline. Nonce: {time.time()}"}]
    }
    res1 = requests.post(f"{GATEWAY_URL}/v1/chat/completions", headers=headers, json=payload)
    print(f"Status Code: {res1.status_code}")
    if res1.status_code == 200:
        data = res1.json()
        print(f"Response: {data['choices'][0]['message']['content']}")
        print(f"Usage: {data['usage']['total_tokens']} tokens (Prompt: {data['usage']['prompt_tokens']}, Completion: {data['usage']['completion_tokens']})")
    else:
        print(f"Error: {res1.text}")

    # TEST 2: Request with Invalid API Key
    print("\n[TEST 2] Request with Fake / Unrecognized Key")
    fake_headers = {"Authorization": "Bearer gw_live_fake_key_404"}
    res2 = requests.post(f"{GATEWAY_URL}/v1/chat/completions", headers=fake_headers, json=payload)
    print(f"Status Code: {res2.status_code} (Expected 401)")
    print(f"Detail: {res2.json().get('detail')}")

    # TEST 3: Request with Over-Budget Tenant (Broke Startup: $1.00 budget, $1.50 spent)
    print("\n[TEST 3] Request with Over-Budget Tenant: Broke Startup")
    broke_headers = {"Authorization": "Bearer gw_live_broke_999"}
    res3 = requests.post(f"{GATEWAY_URL}/v1/chat/completions", headers=broke_headers, json=payload)
    print(f"Status Code: {res3.status_code} (Expected 402 Payment Required)")
    print(f"Detail: {res3.json().get('detail')}")

    # TEST 4: Query Tenant Usage & Cost Ledger API
    print("\n[TEST 4] Querying Live Tenant Usage Ledger (GET /v1/tenant/usage)")
    time.sleep(1.0) # Allow async background DB write to commit
    res4 = requests.get(f"{GATEWAY_URL}/v1/tenant/usage", headers=headers)
    print(f"Status Code: {res4.status_code}")
    usage_data = res4.json()
    print(f"Tenant Name: {usage_data['tenant_name']} (Tier: {usage_data['tier']})")
    print(f"Monthly Budget: ${usage_data['monthly_budget_usd']:.2f}")
    print(f"Current Spend:  ${usage_data['current_spend_usd']:.6f}")
    print(f"Remaining:      ${usage_data['remaining_budget_usd']:.6f}")
    print(f"\nRecent Transactions in Postgres/SQLite Ledger ({len(usage_data['recent_transactions'])} found):")
    for tx in usage_data['recent_transactions']:
        print(f"  * ID: {tx['id']} | Model: {tx['model']} | Tokens: {tx['total_tokens']} | Cost: ${tx['cost_usd']:.6f} | Latency: {tx['latency_ms']}ms | Cached: {tx['is_cached']}")

if __name__ == "__main__":
    test_multi_tenancy_and_ledger()
