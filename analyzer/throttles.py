from rest_framework.throttling import AnonRateThrottle


class LaunchTestRateThrottle(AnonRateThrottle):
    """Rate-limit POST /api/tests/ launches while allowing GET reads freely."""

    scope = "test_launch"

    def allow_request(self, request, view):
        if request.method != "POST":
            return True
        return super().allow_request(request, view)
