from django.contrib import admin
from django.urls import path, include
from django.http import JsonResponse


def health(_request):
    return JsonResponse({'status': 'ok', 'message': 'Fuel route API is running'})

urlpatterns = [
    path('', health),
    path('admin/', admin.site.urls),
    path('api/', include('route_optimizer.urls')),
]
