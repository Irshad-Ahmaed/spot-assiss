import time
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.db import connection
from django.core.cache import cache
from django.conf import settings
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from .serializers import RouteRequestSerializer
from apps.services.route_service import RouteService
from apps.routing.client import ORSRoutingClientError
from apps.optimizer.dp_solver import RouteUnreachableError

class RouteView(APIView):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.route_service = RouteService()

    def get(self, request):
        start_time = time.time()
        serializer = RouteRequestSerializer(data=request.query_params)
        
        if not serializer.is_valid():
            # Retrieve the first validation error field and message
            first_err_field = next(iter(serializer.errors))
            first_err_msg = serializer.errors[first_err_field][0]
            return Response({"error": first_err_msg}, status=status.HTTP_400_BAD_REQUEST)

        origin = serializer.validated_data["origin"]
        destination = serializer.validated_data["destination"]

        try:
            result = self.route_service.get_optimal_route(origin, destination)
            
            # Calculate final metrics latency
            elapsed_ms = int((time.time() - start_time) * 1000)
            result["meta"]["response_time_ms"] = elapsed_ms
            
            return Response(result, status=status.HTTP_200_OK)
            
        except ORSRoutingClientError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except RouteUnreachableError as e:
            return Response({"error": str(e)}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)
        except Exception as e:
            return Response({"error": f"Internal server error: {str(e)}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

@method_decorator(never_cache, name='dispatch')
class HealthView(APIView):
    def get(self, request):
        health_status = {
            "status": "healthy",
            "checks": {
                "database": "untested",
                "redis": "untested",
                "ors_config": "untested"
            }
        }
        
        # Test Database
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
            health_status["checks"]["database"] = "ok"
        except Exception as e:
            health_status["status"] = "unhealthy"
            health_status["checks"]["database"] = f"failed: {str(e)}"
            
        # Test Redis Caching
        try:
            cache.set("health_check_key", "ok", timeout=5)
            val = cache.get("health_check_key")
            if val == "ok":
                health_status["checks"]["redis"] = "ok"
            else:
                raise ValueError("Cache set but retrieved value mismatch")
        except Exception as e:
            health_status["status"] = "unhealthy"
            health_status["checks"]["redis"] = f"failed: {str(e)}"
            
        # Test ORS Settings
        if settings.ORS_API_KEY:
            health_status["checks"]["ors_config"] = "configured"
        else:
            health_status["status"] = "unhealthy"
            health_status["checks"]["ors_config"] = "missing ORS_API_KEY"

        http_status = status.HTTP_200_OK if health_status["status"] == "healthy" else status.HTTP_503_SERVICE_UNAVAILABLE
        return Response(health_status, status=http_status)
