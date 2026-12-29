from django.urls import path

from . import views

app_name = 'requests'

urlpatterns = [
    path('', views.request_list, name='list'),
    path('new/', views.create_request, name='create'),
    path('<int:request_id>/<str:decision>/', views.decide_request, name='decide'),
    path(
        'customer/<int:request_id>/<str:decision>/',
        views.customer_decide_request,
        name='customer_decide',
    ),
]
