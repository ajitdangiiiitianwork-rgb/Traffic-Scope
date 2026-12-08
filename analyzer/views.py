from rest_framework import generics

from .models import TestRun
from .serializers import TestRunCreateSerializer, TestRunDetailSerializer


class TestRunListCreateView(generics.ListCreateAPIView):
    queryset = TestRun.objects.all()
    serializer_class = TestRunCreateSerializer


class TestRunDetailView(generics.RetrieveAPIView):
    queryset = TestRun.objects.prefetch_related("buckets")
    serializer_class = TestRunDetailSerializer