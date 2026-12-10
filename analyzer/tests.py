import socket

import pytest
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.urls import reverse

from analyzer.engine import calculate_percentile, summarize_buckets
from analyzer.models import TestRun
from analyzer.tasks import execute_load_test
from analyzer.throttles import LaunchTestRateThrottle
from analyzer.validators import validate_safe_target_url


def test_validator_blocks_non_http_scheme():
    with pytest.raises(ValidationError):
        validate_safe_target_url("ftp://example.com/file")


def test_validator_blocks_localhost_ip(monkeypatch):
    def fake_getaddrinfo(hostname, port):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)

    with pytest.raises(ValidationError):
        validate_safe_target_url("http://sneaky.com")


def test_validator_allows_public_ip(monkeypatch):
    def fake_getaddrinfo(hostname, port):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)

    validate_safe_target_url("https://example.com")


def test_calculate_percentile_and_summarize_buckets():
    assert calculate_percentile([], 95) == 0.0
    assert calculate_percentile([10.0, 20.0, 30.0, 40.0, 100.0], 95) == 100.0

    summaries = summarize_buckets({0: [(10.0, False), (20.0, True)]})

    assert len(summaries) == 1
    assert summaries[0].bucket_second == 0
    assert summaries[0].request_count == 2
    assert summaries[0].error_count == 1
    assert summaries[0].min_latency_ms == 10.0
    assert summaries[0].avg_latency_ms == 15.0
    assert summaries[0].max_latency_ms == 20.0


@pytest.mark.django_db(transaction=True)
def test_create_test_run_queues_celery_task(client, monkeypatch):
    def fake_getaddrinfo(hostname, port):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    queued_ids = []

    def fake_delay(test_run_id):
        queued_ids.append(test_run_id)

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    monkeypatch.setattr(execute_load_test, "delay", fake_delay)

    response = client.post(
        reverse("testrun-list-create"),
        data={
            "target_url": "https://example.com",
            "method": "GET",
            "total_requests": 20,
            "concurrency": 5,
        },
        content_type="application/json",
    )

    assert response.status_code == 201
    assert TestRun.objects.count() == 1
    assert len(queued_ids) == 1
    assert queued_ids[0] == response.json()["id"]


@pytest.mark.django_db
def test_cannot_cancel_completed_test(client):
    test_run = TestRun.objects.create(
        target_url="https://example.com",
        total_requests=10,
        status=TestRun.Status.COMPLETED,
    )

    response = client.post(reverse("testrun-cancel", args=[test_run.id]))

    assert response.status_code == 400


def test_dashboard_page_renders_200(client):
    response = client.get(reverse("dashboard"))

    assert response.status_code == 200
    assert b"TrafficScope" in response.content


def test_architecture_page_renders_200(client):
    response = client.get(reverse("architecture"))

    assert response.status_code == 200
    assert b"Control Plane vs. Data Plane" in response.content


@pytest.mark.django_db(transaction=True)
def test_launch_endpoint_is_rate_limited(client, monkeypatch):
    cache.clear()
    monkeypatch.setitem(LaunchTestRateThrottle.THROTTLE_RATES, "test_launch", "2/minute")
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda hostname, port: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))],
    )
    monkeypatch.setattr(execute_load_test, "delay", lambda test_run_id: None)

    payload = {
        "target_url": "https://example.com",
        "method": "GET",
        "total_requests": 10,
        "concurrency": 2,
    }

    r1 = client.post(reverse("testrun-list-create"), data=payload, content_type="application/json")
    r2 = client.post(reverse("testrun-list-create"), data=payload, content_type="application/json")
    r3 = client.post(reverse("testrun-list-create"), data=payload, content_type="application/json")
    cache.clear()

    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r3.status_code == 429