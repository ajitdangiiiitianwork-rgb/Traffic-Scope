import math
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass

import httpx


@dataclass
class BucketSummary:
    bucket_second: int
    request_count: int
    error_count: int
    min_latency_ms: float
    avg_latency_ms: float
    p95_latency_ms: float
    max_latency_ms: float


def calculate_percentile(sorted_values: list[float], percentile: float) -> float:
  if not sorted_values:
    return 0.0
  index = math.ceil((percentile / 100) * len(sorted_values)) - 1
  index = max(0, min(index, len(sorted_values) - 1))
  return round(sorted_values[index], 2)


def run_load_test(
  target_url: str,
  method: str,
  total_requests: int,
  concurrency: int,
  is_cancelled: Callable[[], bool] | None = None,
) -> tuple[list[BucketSummary], bool]:
  cancel_event = threading.Event()
  limits = httpx.Limits(
    max_connections=concurrency,
    max_keepalive_connections=concurrency,
  )
  start_time = time.monotonic()

  raw_buckets: dict[int, list[tuple[float, bool]]] = defaultdict(list)

  with httpx.Client(timeout=10.0, limits=limits, follow_redirects=False) as client:

    def fire_one() -> tuple[int, float, bool] | None:
        if cancel_event.is_set():
            return None

        req_start = time.monotonic()
        is_error = False
        try:
            response = client.request(method, target_url)
            if response.status_code >= 400:
                is_error = True
        except httpx.HTTPError:
            is_error = True
        req_end = time.monotonic()

        latency_ms = (req_end - req_start) * 1000
        bucket_second = max(0, int(req_end - start_time))
        return bucket_second, latency_ms, is_error

    with ThreadPoolExecutor(max_workers=concurrency) as executor:
        futures = [executor.submit(fire_one) for _ in range(total_requests)]
        for idx, future in enumerate(as_completed(futures), start=1):
            result = future.result()
            if result is not None:
                bucket_sec, latency_ms, is_error = result
                raw_buckets[bucket_sec].append((latency_ms, is_error))

            if is_cancelled and idx % 10 == 0 and is_cancelled():
                cancel_event.set()
                for pending in futures:
                    pending.cancel()
                break

  return summarize_buckets(raw_buckets), cancel_event.is_set()

def summarize_buckets(
    raw_buckets: dict[int, list[tuple[float, bool]]],
) -> list[BucketSummary]:
    summaries: list[BucketSummary] = []
    for bucket_sec in sorted(raw_buckets.keys()):
        entries = raw_buckets[bucket_sec]
        latencies = sorted(item[0] for item in entries)
        error_count = sum(1 for item in entries if item[1])
        count = len(latencies)
        summaries.append(
            BucketSummary(
                bucket_second=bucket_sec,
                request_count=count,
                error_count=error_count,
                min_latency_ms=round(latencies[0], 2),
                avg_latency_ms=round(sum(latencies) / count, 2),
                p95_latency_ms=calculate_percentile(latencies, 95),
                max_latency_ms=round(latencies[-1], 2),
            )
        )
    return summaries