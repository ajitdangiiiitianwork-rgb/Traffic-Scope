import redis
from celery import shared_task
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .engine import run_load_test
from .models import MetricBucket, TestRun
from .validators import validate_safe_target_url

def cancel_key_for(test_run_id: str) -> str:
  return f"trafficscope:cancel:{test_run_id}"

@shared_task
def execute_load_test(test_run_id: str) -> str:
  test_run = TestRun.objects.filter(id=test_run_id).first()
  if test_run is None:
    return "NOT_FOUND"

  with redis.from_url(
    settings.REDIS_URL,
    socket_connect_timeout=1,
    socket_timeout=1,
  ) as redis_client:
    cancel_key = cancel_key_for(test_run_id)

    if redis_client.exists(cancel_key):
      test_run.status = TestRun.Status.CANCELLED
      test_run.finished_at = timezone.now()
      test_run.save(update_fields=['status', 'finished_at'])
      return TestRun.Status.CANCELLED

    test_run.status = TestRun.Status.RUNNING
    test_run.started_at = timezone.now()
    test_run.save(update_fields=['status', 'started_at'])

    try:
      validate_safe_target_url(test_run.target_url)

      summaries, was_cancelled = run_load_test(
        target_url=test_run.target_url,
        method=test_run.method,
        total_requests=test_run.total_requests,
        concurrency=test_run.concurrency,
        is_cancelled=lambda: bool(redis_client.exists(cancel_key)),
      )

    except Exception as exc:
      if isinstance(exc, ValidationError):
        error_text = "; ".join(exc.messages)
      else:
        error_text = str(exc)

      test_run.status = TestRun.Status.FAILED
      test_run.error_message = error_text
      test_run.finished_at  = timezone.now()
      test_run.save(update_fields=['status', 'finished_at', 'error_message'])
      return TestRun.Status.FAILED

  final_status = (
    TestRun.Status.CANCELLED if was_cancelled else TestRun.Status.COMPLETED
  )

  bucket_objects = [
    MetricBucket(
      test_run=test_run,
      bucket_second=s.bucket_second,
      request_count=s.request_count,
      error_count=s.error_count,
      min_latency_ms=s.min_latency_ms,
      max_latency_ms=s.max_latency_ms,
      avg_latency_ms=s.avg_latency_ms,
      p95_latency_ms=s.p95_latency_ms,
    )
    for s in summaries
  ]

  with transaction.atomic():
    MetricBucket.objects.bulk_create(bucket_objects)
    test_run.status = final_status
    test_run.finished_at = timezone.now()
    test_run.save(update_fields=['status', 'finished_at'])
  
  return final_status