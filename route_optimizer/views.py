from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status

from .serializers import RouteFuelPlanRequestSerializer
from .services import FuelRoutePlanner


class RouteFuelPlanView(APIView):
    def post(self, request):
        serializer = RouteFuelPlanRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            result = FuelRoutePlanner().plan(
                start=serializer.validated_data['start'],
                finish=serializer.validated_data['finish'],
            )
            return Response(result, status=status.HTTP_200_OK)
        except ValueError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as exc:
            return Response(
                {'error': 'Unable to generate fuel route plan.', 'details': str(exc)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
