import redis
from django.conf import settings
from django.db import connection
from django.http import JsonResponse


def healthz(request):
  return JsonResponse({"status": "ok"}, status=200)


def readyz(request):
  checks = {}

  try:
    with connection.cursor() as cursor:
      cursor.execute("SELECT 1")
    checks["database"] = "ok"
  except Exception:
    checks["database"] = "error"

  try:
    with redis.from_url(
      settings.REDIS_URL,
      socket_connect_timeout=1,
      socket_timeout=1,
    ) as client:
        client.ping()
    checks["redis"] = "ok"
  except Exception:
      checks["redis"] = "error"

  all_ok = all(status == "ok" for status in checks.values())
  status_code = 200 if all_ok else 503
  overall_status = "ready" if all_ok else "not_ready"

  return JsonResponse(
    {"status": overall_status, "checks": checks},
    status=status_code,
  )