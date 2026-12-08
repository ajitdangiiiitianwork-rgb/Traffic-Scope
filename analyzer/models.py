import uuid

from django.db import models


class TestRun(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        RUNNING = "RUNNING", "Running"
        COMPLETED = "COMPLETED", "Completed"
        FAILED = "FAILED", "Failed"
        CANCELLED = "CANCELLED", "Cancelled"

    class HttpMethod(models.TextChoices):
        GET = "GET", "GET"
        POST = "POST", "POST"
        HEAD = "HEAD", "HEAD"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    target_url = models.URLField(max_length=500)
    method = models.CharField(
        max_length=10,
        choices=HttpMethod.choices,
        default=HttpMethod.GET,
    )
    total_requests = models.PositiveIntegerField()
    concurrency = models.PositiveIntegerField(default=10)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    error_message = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.method} {self.target_url} ({self.status})"


class MetricBucket(models.Model):
    test_run = models.ForeignKey(
        TestRun,
        on_delete=models.CASCADE,
        related_name="buckets",
    )
    bucket_second = models.PositiveIntegerField()
    request_count = models.PositiveIntegerField(default=0)
    error_count = models.PositiveIntegerField(default=0)
    min_latency_ms = models.FloatField(default=0.0)
    avg_latency_ms = models.FloatField(default=0.0)
    p95_latency_ms = models.FloatField(default=0.0)
    max_latency_ms = models.FloatField(default=0.0)

    class Meta:
        ordering = ["bucket_second"]
        constraints = [
            models.UniqueConstraint(
                fields=["test_run", "bucket_second"],
                name="unique_bucket_per_second",
            )
        ]
        indexes = [
            models.Index(fields=["test_run", "bucket_second"]),
        ]

    def __str__(self):
        return f"Test {self.test_run_id} - {self.bucket_second}s ({self.request_count} reqs)"