import asyncio
import time
from collections import deque


class RateLimiter:
    """Janela deslizante simples: no máximo `max_calls` por `period` segundos.

    Cada fonte tem a sua instância; `acquire()` dorme até haver cota livre,
    então nunca estoura o limite da API — apenas atrasa a chamada.
    """

    def __init__(self, max_calls: int, period: float = 60.0) -> None:
        self.max_calls = max_calls
        self.period = period
        self._calls: deque[float] = deque()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        async with self._lock:
            now = time.monotonic()
            while self._calls and now - self._calls[0] > self.period:
                self._calls.popleft()
            if len(self._calls) >= self.max_calls:
                wait = self.period - (now - self._calls[0])
                await asyncio.sleep(max(wait, 0))
                now = time.monotonic()
                while self._calls and now - self._calls[0] > self.period:
                    self._calls.popleft()
            self._calls.append(time.monotonic())
