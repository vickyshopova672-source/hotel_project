from django.db import connection
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


class HealthView(APIView):
    """Liveness/readiness for Docker and monitoring: the app runs and reaches the database.

    Reveals nothing beyond "ok"/"error".
    """

    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(
        responses={200: inline_serializer("Health", {"status": serializers.CharField()})},
    )
    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
        except Exception:
            return Response({"status": "error"}, status=503)
        return Response({"status": "ok"})
