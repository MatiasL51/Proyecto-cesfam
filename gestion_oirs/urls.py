from django.contrib.auth import views as auth_views
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    SolicitudOIRSViewSet,
    bandeja_derivacion,
    bitacora_auditoria,
    cerrar_solicitud_oirs,
    configuracion_usuario,
    crear_solicitud_oirs,
    dashboard_admin,
    derivar_solicitud_oirs,
    digitalizacion_respaldos,
    encuesta_satisfaccion,
    gestion_funcionarios_establecimientos,
    listar_solicitudes_admin,
    login_usuario,
    logout_usuario,
    mantenedor_roles_permisos,
    panel_kpis,
    probar_conexion_mongo,
    registro_usuario,
    responder_solicitud_oirs,
)

router = DefaultRouter()
router.register(r'solicitudes-oirs', SolicitudOIRSViewSet, basename='solicitud-oirs')

urlpatterns = [
    # Vista 5: Formulario web público de ingreso OIRS (ruta raíz)
    path('', crear_solicitud_oirs, name='crear_solicitud_oirs'),

    # Listado general de solicitudes existente
    path('panel-admin/solicitudes/', listar_solicitudes_admin, name='listar_solicitudes_admin'),

    # Vista 1: Autenticación, cierre de sesión, registro y recuperación de clave
    path('login/', login_usuario, name='login_usuario'),
    path('logout/', logout_usuario, name='logout_usuario'),
    path('registro/', registro_usuario, name='registro'),

    # Recuperación de contraseña (Django auth views)
    path(
        'recuperar-clave/',
        auth_views.PasswordResetView.as_view(template_name='password_reset.html'),
        name='password_reset',
    ),
    path(
        'recuperar-clave/enviado/',
        auth_views.PasswordResetDoneView.as_view(template_name='password_reset_done.html'),
        name='password_reset_done',
    ),
    path(
        'recuperar-clave/<uidb64>/<token>/',
        auth_views.PasswordResetConfirmView.as_view(template_name='password_reset_confirm.html'),
        name='password_reset_confirm',
    ),
    path(
        'recuperar-clave/completado/',
        auth_views.PasswordResetCompleteView.as_view(template_name='password_reset_complete.html'),
        name='password_reset_complete',
    ),

    # Vista 2 y Vista 10: Dashboard principal y Panel de KPIs
    path('dashboard/', dashboard_admin, name='dashboard_admin'),
    path('kpis/', panel_kpis, name='panel_kpis'),

    # Vistas 3, 4 y 12: Administración de roles, funcionarios y cuenta
    path('roles-permisos/', mantenedor_roles_permisos, name='mantenedor_roles_permisos'),
    path('funcionarios-establecimientos/', gestion_funcionarios_establecimientos, name='gestion_funcionarios_establecimientos'),
    path('configuracion-usuario/', configuracion_usuario, name='configuracion_usuario'),

    # Vista 6 y 7: Derivación, respuesta y cierre de caso
    path('bandeja/', bandeja_derivacion, name='bandeja_derivacion'),
    path('solicitudes/<int:pk>/derivar/', derivar_solicitud_oirs, name='derivar_solicitud_oirs'),
    path('solicitudes/<int:pk>/responder/', responder_solicitud_oirs, name='responder_solicitud_oirs'),
    path('solicitudes/<int:pk>/cerrar/', cerrar_solicitud_oirs, name='cerrar_solicitud_oirs'),

    # Vista 8: Digitalización y respaldo documental (general o asociada a una solicitud)
    path('digitalizacion/', digitalizacion_respaldos, name='digitalizacion_respaldos'),
    path('solicitudes/<int:pk>/digitalizacion/', digitalizacion_respaldos, name='digitalizacion_respaldos_solicitud'),

    # Vista 9: Encuestas de satisfacción usuaria
    path('encuesta-satisfaccion/', encuesta_satisfaccion, name='encuesta_satisfaccion'),

    # Vista 11: Bitácora de auditoría y prueba de MongoDB
    path('auditoria/', bitacora_auditoria, name='bitacora_auditoria'),
    path('probar-mongo/', probar_conexion_mongo, name='probar_conexion_mongo'),

    # Rutas de la API REST
    path('api/', include(router.urls)),
]