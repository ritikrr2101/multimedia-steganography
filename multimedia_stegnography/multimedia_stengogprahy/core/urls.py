from django.urls import path
from . import views

urlpatterns = [
    path('', views.landing_view, name='landing'),
    path('register/', views.register_view, name='register'),
    path('capture-face-register/', views.capture_face_register, name='capture_face_register'),
    path('login/', views.login_view, name='login'),
    path('capture-face-login/', views.capture_face_login, name='capture_face_login'),
    path('logout/', views.logout_view, name='logout'),
    path('dashboard/', views.dashboard_view, name='dashboard'),
    path('download/<str:filename>/', views.download_file, name='download_file'),
    path('verify-face-action/', views.verify_face_for_action, name='verify_face_action'),  # Add this line
]