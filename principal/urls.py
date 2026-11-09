from django.urls import path
from . import views

urlpatterns = [
    path('', views.bienvenida, name='bienvenida'),
    path('login/', views.login_view, name='login'),
    path('registro/', views.registro, name='registro'),
    path('prevencion/', views.prevencion, name='prevencion'),
    path('deteccion/', views.deteccion, name='deteccion'),
    path('orientacion/', views.orientacion, name='orientacion'),
    path('canalizacion/', views.canalizacion, name='canalizacion'),
]