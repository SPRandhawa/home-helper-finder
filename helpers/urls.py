from django.urls import path
from django.contrib.auth.views import PasswordChangeView
from django.urls import reverse_lazy

from . import views

app_name = 'helpers'

urlpatterns = [
    path('', views.list_helpers, name='list'),
    path('browse/', views.browse_helpers, name='browse'),
    path('jobs-requests/', views.jobs_and_requests, name='jobs_requests'),
    path('schedule/', views.helper_schedule, name='schedule'),
    path('track-map/', views.helper_track_map, name='track_map'),
    path('track-map/route/', views.helper_track_route, name='track_route'),
    path('notifications/', views.helper_notifications, name='notifications'),
    path('recent-activity/', views.helper_recent_activity, name='recent_activity'),
    path('help-center/', views.helper_help_center, name='help_center'),
    path(
        'send-request/<str:customer_username>/',
        views.send_request_to_customer,
        name='send_request',
    ),
    path('profile/', views.helper_profile, name='profile'),
    path('profile/photo/', views.profile_photo, name='profile_photo'),
    path(
        'password-change/',
        PasswordChangeView.as_view(
            template_name='helpers/password_change_form.html',
            success_url=reverse_lazy('helpers:profile'),
        ),
        name='password_change',
    ),
]
