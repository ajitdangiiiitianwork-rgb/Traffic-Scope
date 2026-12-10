import redis
from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404, render
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import TestRun
from .serializers import TestRunCreateSerializer, TestRunDetailSerializer
from .tasks import cancel_key_for, execute_load_test
from .throttles import LaunchTestRateThrottle


class TestRunListCreateView(generics.ListCreateAPIView):
    queryset = TestRun.objects.all()
    serializer_class = TestRunCreateSerializer
    throttle_classes = [LaunchTestRateThrottle]

    def perform_create(self, serializer):
        test_run = serializer.save()
        transaction.on_commit(lambda: execute_load_test.delay(str(test_run.id)))


class TestRunDetailView(generics.RetrieveAPIView):
    queryset = TestRun.objects.prefetch_related("buckets")
    serializer_class = TestRunDetailSerializer


class TestRunCancelView(APIView):
    def post(self, request, pk):
        test_run = get_object_or_404(TestRun, pk=pk)

        if test_run.status in (
            TestRun.Status.COMPLETED,
            TestRun.Status.FAILED,
            TestRun.Status.CANCELLED,
        ):
            return Response(
                {"detail": f"Test is already {test_run.status}."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with redis.from_url(
            settings.REDIS_URL,
            socket_connect_timeout=1,
            socket_timeout=1,
        ) as redis_client:
            redis_client.setex(cancel_key_for(str(test_run.id)), 3600, "1")

        return Response(
            {"id": str(test_run.id), "status": "cancellation_requested"},
            status=status.HTTP_200_OK,
        )


@ensure_csrf_cookie
def dashboard(request):
    return render(request, "analyzer/dashboard.html")


def architecture(request):
    return render(request, "analyzer/architecture.html")