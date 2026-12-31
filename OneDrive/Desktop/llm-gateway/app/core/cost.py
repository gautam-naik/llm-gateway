# Pricing per 1,000,000 tokens (USD)
MODEL_PRICING = {
    # Groq Models
    "llama-3.3-70b-versatile": {
        "prompt": 0.59,      # $0.59 per 1M prompt tokens
        "completion": 0.79   # $0.79 per 1M completion tokens
    },
    "llama3-8b-8192": {
        "prompt": 0.05,
        "completion": 0.08
    },
    "mixtral-8x7b-32768": {
        "prompt": 0.24,
        "completion": 0.24
    },
    # OpenRouter / Gemini Free / Backup Models
    "nvidia/nemotron-3.5-lightning:free": {
        "prompt": 0.00,
        "completion": 0.00
    },
    "liquid/lfm-3-1.7b:free": {
        "prompt": 0.00,
        "completion": 0.00
    },
    # Standard OpenAI Fallback Pricing
    "default": {
        "prompt": 0.15,
        "completion": 0.60
    }
}

def calculate_cost(model: str, prompt_tokens: int, completion_tokens: int, is_cached: bool = False) -> float:
    """Calculates request cost in USD. Cached requests cost $0.00."""
    if is_cached:
        return 0.0

    pricing = MODEL_PRICING.get(model, MODEL_PRICING["default"])
    prompt_cost = (prompt_tokens / 1_000_000.0) * pricing["prompt"]
    completion_cost = (completion_tokens / 1_000_000.0) * pricing["completion"]
    
    return round(prompt_cost + completion_cost, 6)
