from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import MetricBucket, TestRun
from .validators import validate_safe_target_url


class MetricBucketSerializer(serializers.ModelSerializer):
    class Meta:
        model = MetricBucket
        fields = [
            "bucket_second",
            "request_count",
            "error_count",
            "min_latency_ms",
            "avg_latency_ms",
            "p95_latency_ms",
            "max_latency_ms",
        ]


class TestRunCreateSerializer(serializers.ModelSerializer):
    total_requests = serializers.IntegerField(min_value=1, max_value=100_000)
    concurrency = serializers.IntegerField(min_value=1, max_value=100, default=10)

    class Meta:
        model = TestRun
        fields = [
            "id",
            "target_url",
            "method",
            "total_requests",
            "concurrency",
            "status",
            "created_at",
        ]
        read_only_fields = ["id", "status", "created_at"]

    def validate_target_url(self, value):
        try:
            validate_safe_target_url(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc
        return value


class TestRunDetailSerializer(serializers.ModelSerializer):
    buckets = MetricBucketSerializer(many=True, read_only=True)

    class Meta:
        model = TestRun
        fields = [
            "id",
            "target_url",
            "method",
            "total_requests",
            "concurrency",
            "status",
            "error_message",
            "created_at",
            "started_at",
            "finished_at",
            "buckets",
        ]