import pytest
import redis
from django.urls import reverse


class FakeRedis:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def ping(self):
        return True


def test_healthz_returns_200(client):
    response = client.get(reverse("healthz"))

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.django_db
def test_readyz_returns_200_when_dependencies_are_up(client, monkeypatch):
    monkeypatch.setattr(redis, "from_url", lambda *args, **kwargs: FakeRedis())

    response = client.get(reverse("readyz"))

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "checks": {"database": "ok", "redis": "ok"},
    }


@pytest.mark.django_db
def test_readyz_returns_503_when_redis_is_down(client, monkeypatch):
    def fail_redis(*args, **kwargs):
        raise redis.ConnectionError("Redis unreachable")

    monkeypatch.setattr(redis, "from_url", fail_redis)

    response = client.get(reverse("readyz"))

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "checks": {"database": "ok", "redis": "error"},
    }