import time
from enum import Enum
import structlog

logger = structlog.get_logger()

class CircuitState(str, Enum):
    CLOSED = "CLOSED"       # Healthy: Requests pass through
    OPEN = "OPEN"           # Tripped: Requests fail fast / redirect to fallback
    HALF_OPEN = "HALF_OPEN" # Testing: Allowing one canary request to test recovery

class CircuitBreaker:
    """
    Lightweight, thread-safe Circuit Breaker state machine.
    Protects downstream providers from being hammered when degraded.
    """
    def __init__(
        self,
        provider_name: str,
        failure_threshold: int = 3,       # Number of failures before tripping
        recovery_timeout_seconds: int = 30 # Seconds to stay OPEN before testing recovery
    ):
        self.provider_name = provider_name
        self.failure_threshold = failure_threshold
        self.recovery_timeout_seconds = recovery_timeout_seconds

        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.last_state_change = time.time()

    def allow_request(self) -> bool:
        """Determines whether a request should be attempted with this provider."""
        current_time = time.time()

        if self.state == CircuitState.CLOSED:
            return True

        if self.state == CircuitState.OPEN:
            # Check if cooldown has expired
            if current_time - self.last_state_change > self.recovery_timeout_seconds:
                self.state = CircuitState.HALF_OPEN
                self.last_state_change = current_time
                logger.info(
                    "circuit_breaker_half_open",
                    provider=self.provider_name,
                    msg="Cooldown expired. Testing canary request."
                )
                return True
            return False

        if self.state == CircuitState.HALF_OPEN:
            # In half-open, let requests through one by one
            return True

        return False

    def record_success(self):
        """Called when a request to this provider succeeds."""
        if self.state != CircuitState.CLOSED:
            logger.info(
                "circuit_breaker_recovered",
                provider=self.provider_name,
                msg="Provider recovered! Resetting circuit to CLOSED."
            )
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.last_state_change = time.time()

    def record_failure(self, error_msg: str = ""):
        """Called when a request to this provider fails."""
        self.failure_count += 1
        logger.warn(
            "circuit_breaker_recorded_failure",
            provider=self.provider_name,
            failures=self.failure_count,
            threshold=self.failure_threshold,
            error=error_msg
        )

        if self.state == CircuitState.HALF_OPEN or self.failure_count >= self.failure_threshold:
            self.state = CircuitState.OPEN
            self.last_state_change = time.time()
            logger.error(
                "circuit_breaker_tripped_open",
                provider=self.provider_name,
                msg="Circuit tripped to OPEN! Provider will be bypassed."
            )
