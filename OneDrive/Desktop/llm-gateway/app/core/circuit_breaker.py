import time
from enum import Enum

class CircuitBreakerState(Enum):
    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"

class CircuitBreakerOpenException(Exception):
    """Raised when request is rejected because the circuit is OPEN."""
    pass

CircuitBreakerOpenError = CircuitBreakerOpenException

class CircuitBreaker:
    def __init__(self, name: str, failure_threshold: int = 3, recovery_timeout: float = 30.0):
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.state = CircuitBreakerState.CLOSED
        self.failure_count = 0
        self.last_state_change = time.time()

    def _update_state(self):
        now = time.time()
        if self.state == CircuitBreakerState.OPEN:
            if now - self.last_state_change > self.recovery_timeout:
                print(f"[CIRCUIT BREAKER: {self.name}] Transitioning OPEN -> HALF_OPEN (Trial probe allowed)")
                self.state = CircuitBreakerState.HALF_OPEN
                self.last_state_change = now

    async def call(self, func, *args, **kwargs):
        self._update_state()

        if self.state == CircuitBreakerState.OPEN:
            raise CircuitBreakerOpenException(f"Provider '{self.name}' circuit is OPEN. Outage detected.")

        try:
            result = await func(*args, **kwargs)
            if self.state == CircuitBreakerState.HALF_OPEN:
                print(f"[CIRCUIT BREAKER: {self.name}] Probe successful. Transitioning HALF_OPEN -> CLOSED")
                self.state = CircuitBreakerState.CLOSED
                self.failure_count = 0
                self.last_state_change = time.time()
            elif self.state == CircuitBreakerState.CLOSED:
                self.failure_count = 0
            return result

        except Exception as e:
            self.failure_count += 1
            now = time.time()
            print(f"[CIRCUIT BREAKER: {self.name}] Error caught (Count: {self.failure_count}/{self.failure_threshold}): {e}")

            if self.failure_count >= self.failure_threshold or self.state == CircuitBreakerState.HALF_OPEN:
                print(f"[CIRCUIT BREAKER: {self.name}] Threshold reached! Tripping circuit -> OPEN for {self.recovery_timeout}s")
                self.state = CircuitBreakerState.OPEN
                self.last_state_change = now

            raise e
