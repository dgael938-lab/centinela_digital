from django.urls import path
from .views import (
    login_view,
    registro_view,
    evaluacion_view,
    orientacion_view,
    seguimiento_view,
    estadisticas_view,
    perfil_view,
    cerrar_sesion_view,
    recuperar_password_view,
    canalizacion_view,
    deteccion_view,
    chappie_view,
    chappie_api_view,
    guardar_ficha_qr_view,
    auxilio_qr_view,
)

urlpatterns = [
    path('', login_view, name='login'),
    path('registro/', registro_view, name='registro'),
    path('evaluacion/', evaluacion_view, name='evaluacion'),
    path('orientacion/', orientacion_view, name='orientacion'),
    path('seguimiento/', seguimiento_view, name='seguimiento'),
    path('estadisticas/', estadisticas_view, name='estadisticas'),
    path('perfil/', perfil_view, name='perfil'),
    path("cerrar-sesion/",cerrar_sesion_view, name="cerrar_sesion"),
    path("recuperar-password/", recuperar_password_view, name="recuperar_password"),
    path('canalizacion/', canalizacion_view, name='canalizacion'),
    path('deteccion/', deteccion_view, name='deteccion'),
    path('chappie/', chappie_view, name='chappie'),
    path("chappie/api/", chappie_api_view, name="chappie_api"),
    path('api/ficha-qr/guardar/', guardar_ficha_qr_view, name='guardar_ficha_qr'),
    path('auxilio/', auxilio_qr_view, name='auxilio_qr'),

]