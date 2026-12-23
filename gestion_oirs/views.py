from functools import wraps

from django.contrib import messages
from django.db import IntegrityError, transaction
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.permissions import AllowAny, IsAdminUser

from .forms import (
    CierreSolicitudOIRSForm,
    DerivacionOIRSForm,
    DocumentoRespaldoForm,
    EncuestaSatisfaccionForm,
    RegistroFuncionarioForm,
    SolicitudOIRSForm,
)
from .models import (
    DerivacionOIRS,
    DocumentoRespaldo,
    Establecimiento,
    PerfilFuncionario,
    SolicitudOIRS,
)
from .mongo_conector import mongo_db
from .notificaciones import enviar_notificacion_oirs
from .serializers import SolicitudOIRSSerializer


def _obtener_rol_usuario(user):
    """Obtiene el rol operativo del usuario o infiere un rol base si aún no tiene perfil."""
    if not user.is_authenticated:
        return None
    perfil = PerfilFuncionario.objects.filter(usuario=user, activo=True).first()
    if perfil:
        return perfil.rol
    if user.is_superuser or user.is_staff:
        return 'administrador'
    return 'digitador_administrativo'


def _es_administrador(user):
    return user.is_superuser or _obtener_rol_usuario(user) == 'administrador'


def solo_administrador(vista):
    """Exige sesión iniciada y rol de administrador (403 en caso contrario)."""
    @wraps(vista)
    def envoltura(request, *args, **kwargs):
        if not _es_administrador(request.user):
            raise PermissionDenied
        return vista(request, *args, **kwargs)
    return login_required(envoltura)


def _registrar_auditoria_segura(request, evento, folio=None, establecimiento='', detalle=''):
    """Intenta registrar un evento en MongoDB sin romper el flujo si Mongo no está disponible."""
    try:
        documento = {
            "establecimiento": establecimiento or "Red Salud Padre Las Casas",
            "evento": evento,
            "folio_relacionado_mysql": folio,
            "usuario": request.user.username if request.user.is_authenticated else "anonimo",
            "detalle_operacion": detalle,
            "metadatos_cliente": {
                "navegador": request.META.get('HTTP_USER_AGENT', 'Desconocido')[:80],
                "metodo_http": request.method,
            },
        }
        mongo_db.registrar_log_auditoria(documento)
    except Exception:
        pass


# ==========================================
# API REST
# ==========================================
class SolicitudOIRSViewSet(viewsets.ModelViewSet):
    queryset = SolicitudOIRS.objects.all().order_by('-fecha_creacion')
    serializer_class = SolicitudOIRSSerializer

    def get_permissions(self):
        if self.action == 'create':
            permission_classes = [AllowAny]
        else:
            permission_classes = [IsAdminUser]
        return [permission() for permission in permission_classes]


# ==========================================
# VISTA 1: ACCESO LOGIN Y CIERRE DE SESIÓN
# ==========================================
def login_usuario(request):
    if request.user.is_authenticated:
        return redirect('dashboard_admin')

    if request.method == 'POST':
        identificador = (request.POST.get('username') or '').strip()
        password = request.POST.get('password') or ''

        # Permite iniciar sesión por username o correo electrónico
        usuario_obj = User.objects.filter(email__iexact=identificador).first()
        username_login = usuario_obj.username if usuario_obj else identificador

        user = authenticate(request, username=username_login, password=password)
        if user is not None:
            if not user.is_active:
                messages.error(request, 'Su cuenta se encuentra inactiva. Contacte al Administrador.')
                return render(request, 'login.html')

            login(request, user)
            rol = _obtener_rol_usuario(user)
            _registrar_auditoria_segura(
                request,
                evento="LOGIN_EXITOSO",
                detalle=f"Inicio de sesión con rol {rol}",
            )
            messages.success(request, f"Bienvenida/o, {user.get_full_name() or user.username}.")

            if rol == 'encargado_oirs' or rol == 'referente_tecnico':
                return redirect('bandeja_derivacion')
            if rol == 'direccion_consulta':
                return redirect('panel_kpis')
            return redirect('dashboard_admin')

        _registrar_auditoria_segura(
            request,
            evento="LOGIN_FALLIDO",
            detalle=f"Intento fallido para '{identificador}'",
        )
        messages.error(request, 'Credenciales inválidas. Verifique su usuario/correo y contraseña.')

    return render(request, 'login.html')


@login_required
def logout_usuario(request):
    _registrar_auditoria_segura(request, evento="LOGOUT", detalle="Cierre de sesión de usuario")
    logout(request)
    messages.info(request, 'Sesión cerrada correctamente.')
    return redirect('login_usuario')


@solo_administrador
def registro_usuario(request):
    if request.method == 'POST':
        form = RegistroFuncionarioForm(request.POST)
        if form.is_valid():
            try:
                with transaction.atomic():
                    user = form.save(commit=False)
                    user.email = (form.cleaned_data.get('email') or '').strip()
                    user.first_name = (form.cleaned_data.get('first_name') or '').strip()
                    user.last_name = (form.cleaned_data.get('last_name') or '').strip()
                    user.is_active = True
                    user.save()

                    PerfilFuncionario.objects.create(
                        usuario=user,
                        rut=form.cleaned_data['rut'],
                        rol='digitador_administrativo',
                        establecimiento=form.cleaned_data['establecimiento'],
                        unidad_cargo=(form.cleaned_data.get('unidad_cargo') or '').strip(),
                        activo=True,
                    )

                _registrar_auditoria_segura(
                    request,
                    evento="REGISTRO_USUARIO_FUNCIONARIO",
                    establecimiento=(
                        form.cleaned_data['establecimiento'].nombre
                        if form.cleaned_data['establecimiento']
                        else "Red Salud Padre Las Casas"
                    ),
                    detalle=f"Nueva cuenta registrada: {user.username}",
                )
                messages.success(request, f'Cuenta de {user.username} registrada correctamente.')
                return redirect('registro')
            except IntegrityError:
                messages.error(
                    request,
                    'Ya existe un registro con ese nombre de usuario o RUT. Verifique los datos ingresados.',
                )
    else:
        form = RegistroFuncionarioForm()

    return render(request, 'registro.html', {'form': form})


# ==========================================
# VISTA 2 Y VISTA 10: DASHBOARD Y KPIs
# ==========================================
@login_required
def dashboard_admin(request):
    total_solicitudes = SolicitudOIRS.objects.count()
    abiertas = SolicitudOIRS.objects.exclude(estado='cerrada').count()
    cerradas = SolicitudOIRS.objects.filter(estado='cerrada').count()
    ultimas_solicitudes = SolicitudOIRS.objects.all().order_by('-fecha_creacion')[:8]

    contexto = {
        'rol_actual': _obtener_rol_usuario(request.user),
        'es_administrador': _es_administrador(request.user),
        'total_solicitudes': total_solicitudes,
        'solicitudes_abiertas': abiertas,
        'solicitudes_cerradas': cerradas,
        'ultimas_solicitudes': ultimas_solicitudes,
    }
    return render(request, 'dashboard_admin.html', contexto)


@login_required
def panel_kpis(request):
    solicitudes = SolicitudOIRS.objects.all()
    total = solicitudes.count()
    cerradas_a_tiempo = 0
    for s in solicitudes.filter(estado='cerrada', fecha_cierre__isnull=False, fecha_vencimiento__isnull=False):
        if s.fecha_cierre <= s.fecha_vencimiento:
            cerradas_a_tiempo += 1

    cumplimiento_pct = round((cerradas_a_tiempo / total) * 100, 1) if total > 0 else 0.0

    por_motivo = []
    for codigo, etiqueta in SolicitudOIRS.MOTIVO_CHOICES:
        por_motivo.append({
            'etiqueta': etiqueta,
            'cantidad': solicitudes.filter(motivo=codigo).count(),
        })

    por_establecimiento = []
    for codigo, etiqueta in SolicitudOIRS.LOCAL_CHOICES:
        por_establecimiento.append({
            'etiqueta': etiqueta,
            'cantidad': solicitudes.filter(local_atencion=codigo).count(),
        })

    contexto = {
        'total': total,
        'cumplimiento_pct': cumplimiento_pct,
        'por_motivo': por_motivo,
        'por_establecimiento': por_establecimiento,
    }
    return render(request, 'panel_kpis.html', contexto)


# ==========================================
# VISTAS 3, 4 Y 12: ROLES, FUNCIONARIOS Y CONFIGURACIÓN
# ==========================================
@solo_administrador
def mantenedor_roles_permisos(request):
    perfiles = PerfilFuncionario.objects.select_related('usuario', 'establecimiento').all()
    if request.method == 'POST':
        perfil_id = request.POST.get('perfil_id')
        nuevo_rol = request.POST.get('rol')
        perfil = get_object_or_404(PerfilFuncionario, pk=perfil_id)
        if nuevo_rol in dict(PerfilFuncionario.ROL_CHOICES):
            perfil.rol = nuevo_rol
            perfil.save()
            _registrar_auditoria_segura(
                request,
                evento="CAMBIO_ROL_USUARIO",
                detalle=f"Perfil {perfil.usuario.username} actualizado a {nuevo_rol}",
            )
            messages.success(request, 'Rol actualizado correctamente.')
        return redirect('mantenedor_roles_permisos')

    return render(
        request,
        'roles_permisos.html',
        {'perfiles': perfiles, 'roles_choices': PerfilFuncionario.ROL_CHOICES},
    )


@login_required
def gestion_funcionarios_establecimientos(request):
    establecimientos = Establecimiento.objects.all().order_by('nombre', 'id')
    funcionarios = (
        PerfilFuncionario.objects.select_related('usuario', 'establecimiento')
        .all()
        .order_by('id')
    )

    filtro_est = request.GET.get('establecimiento', '')
    if filtro_est:
        funcionarios = funcionarios.filter(establecimiento__id=filtro_est)

    paginator = Paginator(funcionarios, 10)
    page_obj = paginator.get_page(request.GET.get('page'))

    return render(
        request,
        'funcionarios_establecimientos.html',
        {
            'establecimientos': establecimientos,
            'page_obj': page_obj,
            'filtro_est': filtro_est,
        },
    )


@login_required
def configuracion_usuario(request):
    perfil = PerfilFuncionario.objects.filter(usuario=request.user).first()
    if request.method == 'POST':
        request.user.first_name = (request.POST.get('first_name') or '').strip()
        request.user.last_name = (request.POST.get('last_name') or '').strip()
        request.user.email = (request.POST.get('email') or '').strip()
        request.user.save()
        _registrar_auditoria_segura(
            request,
            evento="ACTUALIZACION_CUENTA",
            detalle="Actualización de datos básicos de usuario",
        )
        messages.success(request, 'Información de cuenta actualizada.')
        return redirect('configuracion_usuario')

    return render(request, 'configuracion_usuario.html', {'perfil': perfil})


# ==========================================
# VISTA 5: INGRESO Y REGISTRO DE SOLICITUDES OIRS
# ==========================================
def crear_solicitud_oirs(request):
    if request.method == 'POST':
        form = SolicitudOIRSForm(request.POST)
        if form.is_valid():
            solicitud = form.save(commit=False)
            if request.user.is_authenticated:
                solicitud.registrado_por = request.user

            if not solicitud.establecimiento:
                nombre_local = dict(SolicitudOIRS.LOCAL_CHOICES).get(solicitud.local_atencion, '')
                solicitud.establecimiento = Establecimiento.objects.filter(
                    nombre__iexact=nombre_local
                ).first()

            solicitud.save()

            establecimiento_nombre = (
                solicitud.establecimiento.nombre
                if solicitud.establecimiento
                else solicitud.get_local_atencion_display()
            )
            folio_ref = solicitud.folio or str(solicitud.pk)

            if solicitud.correo_electronico:
                enviar_notificacion_oirs(
                    destinatario=solicitud.correo_electronico,
                    folio=folio_ref,
                    estado_actual=solicitud.get_estado_display(),
                    establecimiento=establecimiento_nombre,
                    observacion="Solicitud OIRS registrada con plazo normativo de 15 días hábiles.",
                )

            _registrar_auditoria_segura(
                request,
                evento="INGRESO_SOLICITUD_OIRS",
                folio=solicitud.folio or solicitud.pk,
                establecimiento=establecimiento_nombre,
                detalle=f"Ingreso de solicitud motivo '{solicitud.get_motivo_display()}'",
            )

            folio_texto = f" Folio asignado: {solicitud.folio}." if solicitud.folio else ""
            messages.success(
                request,
                f"¡Su solicitud OIRS ha sido enviada exitosamente!{folio_texto} Plazo normativo: 15 días hábiles.",
            )
            return redirect('crear_solicitud_oirs')
    else:
        form = SolicitudOIRSForm()

    return render(request, 'formulario_oirs.html', {'form': form})


@login_required
def listar_solicitudes_admin(request):
    rol = _obtener_rol_usuario(request.user)
    if rol not in ('administrador', 'encargado_oirs', 'digitador_administrativo', 'referente_tecnico', 'direccion_consulta'):
        messages.error(request, 'No tiene permisos para acceder al listado general de solicitudes.')
        return redirect('dashboard_admin')

    solicitudes = SolicitudOIRS.objects.all().order_by('-fecha_creacion')
    return render(request, 'listar_solicitudes.html', {'solicitudes': solicitudes})


# ==========================================
# VISTA 6: BANDEJA Y DERIVACIÓN INTERNA
# ==========================================
@login_required
def bandeja_derivacion(request):
    estado_filtro = request.GET.get('estado', '')
    solicitudes = SolicitudOIRS.objects.all().order_by('-fecha_creacion')
    if estado_filtro:
        solicitudes = solicitudes.filter(estado=estado_filtro)

    return render(
        request,
        'bandeja_derivacion.html',
        {
            'solicitudes': solicitudes,
            'estado_filtro': estado_filtro,
            'estados_choices': SolicitudOIRS.ESTADO_CHOICES,
        },
    )


@login_required
def derivar_solicitud_oirs(request, pk):
    solicitud = get_object_or_404(SolicitudOIRS, pk=pk)
    if solicitud.bloqueado or solicitud.estado == 'cerrada':
        messages.warning(request, 'La solicitud está cerrada y bloqueada; no admite nuevas derivaciones.')
        return redirect('bandeja_derivacion')

    if request.method == 'POST':
        form = DerivacionOIRSForm(request.POST)
        if form.is_valid():
            derivacion = form.save(commit=False)
            derivacion.solicitud = solicitud
            derivacion.derivado_por = request.user
            derivacion.save()

            solicitud.estado = form.cleaned_data['nuevo_estado']
            solicitud.save(update_fields=['estado'])

            _registrar_auditoria_segura(
                request,
                evento="DERIVACION_INTERNA_OIRS",
                folio=solicitud.folio or solicitud.pk,
                establecimiento=solicitud.get_local_atencion_display(),
                detalle=f"Derivada a {derivacion.unidad_destino} (estado: {solicitud.estado})",
            )
            messages.success(request, f"Derivación registrada para el folio {solicitud.folio or solicitud.pk}.")
            return redirect('bandeja_derivacion')
    else:
        form = DerivacionOIRSForm()

    historial = (
        DerivacionOIRS.objects.filter(solicitud=solicitud)
        .select_related('derivado_por', 'referente_asignado')
        .order_by('-fecha_derivacion')
    )
    return render(
        request,
        'derivar_solicitud.html',
        {'solicitud': solicitud, 'form': form, 'historial': historial},
    )


# ==========================================
# VISTA 7: EMISIÓN DE RESPUESTAS Y CIERRE
# ==========================================
@login_required
def responder_solicitud_oirs(request, pk):
    solicitud = get_object_or_404(SolicitudOIRS, pk=pk)

    if solicitud.bloqueado or solicitud.estado == 'cerrada':
        messages.info(request, 'Esta solicitud ya fue cerrada y bloqueada; no admite modificaciones en la respuesta.')
        return redirect('bandeja_derivacion')

    if request.method == 'POST':
        respuesta_texto = (request.POST.get('respuesta_oficial') or '').strip()
        medio_notif = (request.POST.get('medio_notificacion') or '').strip()

        if not respuesta_texto:
            messages.error(request, 'Debe ingresar el texto de la respuesta antes de guardar.')
        else:
            solicitud.respuesta_oficial = respuesta_texto
            if medio_notif in dict(SolicitudOIRS.MEDIO_NOTIFICACION_CHOICES):
                solicitud.medio_notificacion = medio_notif
            solicitud.respondido_por = request.user
            solicitud.estado = 'respondida'
            solicitud.save(update_fields=['respuesta_oficial', 'medio_notificacion', 'respondido_por', 'estado'])

            _registrar_auditoria_segura(
                request,
                evento="RESPUESTA_SOLICITUD_OIRS",
                folio=solicitud.folio or solicitud.pk,
                establecimiento=solicitud.get_local_atencion_display(),
                detalle="Respuesta registrada para el folio (estado actualizado a Respondida)",
            )
            messages.success(request, f"Respuesta guardada para el folio {solicitud.folio or solicitud.pk}.")
            return redirect('bandeja_derivacion')

    return render(
        request,
        'responder_solicitud_oirs.html',
        {
            'solicitud': solicitud,
            'medios_choices': SolicitudOIRS.MEDIO_NOTIFICACION_CHOICES,
        },
    )


@login_required
def cerrar_solicitud_oirs(request, pk):
    solicitud = get_object_or_404(SolicitudOIRS, pk=pk)

    if solicitud.bloqueado or solicitud.estado == 'cerrada':
        messages.info(request, 'Esta solicitud ya fue cerrada y bloqueada por integridad de auditoría.')
        return render(request, 'cerrar_solicitud.html', {'solicitud': solicitud, 'form': None})

    if request.method == 'POST':
        form = CierreSolicitudOIRSForm(request.POST, instance=solicitud)
        if form.is_valid():
            cierre = form.save(commit=False)
            cierre.estado = 'cerrada'
            cierre.bloqueado = True
            cierre.respondido_por = request.user
            cierre.fecha_cierre = timezone.now()
            cierre.save()

            establecimiento_nombre = cierre.get_local_atencion_display()
            folio_ref = cierre.folio or str(cierre.pk)

            if cierre.correo_electronico:
                enviar_notificacion_oirs(
                    destinatario=cierre.correo_electronico,
                    folio=folio_ref,
                    estado_actual=cierre.get_estado_display(),
                    establecimiento=establecimiento_nombre,
                    observacion="Solicitud OIRS cerrada con respuesta oficial registrada.",
                )

            _registrar_auditoria_segura(
                request,
                evento="CIERRE_SOLICITUD_OIRS",
                folio=cierre.folio or cierre.pk,
                establecimiento=establecimiento_nombre,
                detalle=f"Respuesta emitida y folio cerrado vía {cierre.get_medio_notificacion_display()}",
            )
            messages.success(request, 'Respuesta oficial emitida y solicitud cerrada de forma inmutable.')
            return redirect('bandeja_derivacion')
    else:
        form = CierreSolicitudOIRSForm(instance=solicitud)

    return render(request, 'cerrar_solicitud.html', {'solicitud': solicitud, 'form': form})


# ==========================================
# VISTA 8: DIGITALIZACIÓN Y RESPALDO DOCUMENTAL
# ==========================================
@login_required
def digitalizacion_respaldos(request, pk=None):
    solicitudes_recientes = SolicitudOIRS.objects.all().order_by('-fecha_creacion')[:30]
    solicitud = get_object_or_404(SolicitudOIRS, pk=pk) if pk else SolicitudOIRS.objects.first()
    documentos = DocumentoRespaldo.objects.select_related('solicitud').all()[:20]

    if request.method == 'POST' and solicitud:
        form = DocumentoRespaldoForm(request.POST, request.FILES)
        if form.is_valid():
            doc = form.save(commit=False)
            doc.solicitud = solicitud
            doc.subido_por = request.user
            doc.save()

            _registrar_auditoria_segura(
                request,
                evento="CARGA_DOCUMENTO_RESPALDO",
                folio=solicitud.folio or solicitud.pk,
                establecimiento=solicitud.get_local_atencion_display(),
                detalle=f"Documento '{doc.titulo}' ({doc.get_tipo_documento_display()}) cargado",
            )
            messages.success(request, 'Documento digitalizado y asociado al folio correctamente.')
            return redirect('digitalizacion_respaldos', pk=solicitud.pk)
    else:
        form = DocumentoRespaldoForm()

    return render(
        request,
        'digitalizacion.html',
        {
            'solicitud': solicitud,
            'solicitudes': solicitudes_recientes,
            'form': form,
            'documentos': documentos,
        },
    )


# ==========================================
# VISTA 9: ENCUESTAS DE SATISFACCIÓN USUARIA
# ==========================================
def encuesta_satisfaccion(request):
    if request.method == 'POST':
        form = EncuestaSatisfaccionForm(request.POST)
        if form.is_valid():
            datos = form.cleaned_data
            documento_encuesta = {
                "tipo": "ENCUESTA_SATISFACCION_ANONIMA",
                "establecimiento": datos['establecimiento'],
                "tiempo_espera": int(datos['tiempo_espera']),
                "trato_recibido": int(datos['trato_recibido']),
                "resolutividad": int(datos['resolutividad']),
                "comentario_opcional": datos.get('comentario_opcional', ''),
                "fecha_registro": timezone.now().isoformat(),
            }
            try:
                if hasattr(mongo_db, 'registrar_encuesta_satisfaccion'):
                    mongo_db.registrar_encuesta_satisfaccion(documento_encuesta)
                else:
                    mongo_db.registrar_log_auditoria(documento_encuesta)
                messages.success(request, '¡Gracias! Su encuesta anónima de satisfacción fue registrada.')
            except Exception as e:
                messages.warning(request, f'Encuesta validada; no se pudo conectar a MongoDB: {e}')
            return redirect('encuesta_satisfaccion')
    else:
        form = EncuestaSatisfaccionForm()

    return render(request, 'encuesta_satisfaccion.html', {'form': form})


# ==========================================
# VISTA 11: BITÁCORA DE AUDITORÍA Y PRUEBA MONGO
# ==========================================
@login_required
def bitacora_auditoria(request):
    logs = []
    error_mongo = None
    try:
        if hasattr(mongo_db, 'obtener_ultimos_logs'):
            raw_logs = mongo_db.obtener_ultimos_logs(limite=50)
        elif hasattr(mongo_db, 'consultar_log_por_criterio'):
            raw_logs = mongo_db.consultar_log_por_criterio({}) or []
        else:
            raw_logs = []

        for item in raw_logs:
            doc = dict(item) if isinstance(item, dict) else {}
            fecha_valor = (
                doc.get('fecha_registro')
                or doc.get('fecha')
                or doc.get('timestamp')
                or '-'
            )
            if isinstance(fecha_valor, str) and 'T' in fecha_valor:
                fecha_valor = fecha_valor.replace('T', ' ')[:19]
            doc['fecha_mostrada'] = fecha_valor
            logs.append(doc)
    except Exception as e:
        error_mongo = str(e)

    return render(request, 'bitacora_auditoria.html', {'logs': logs, 'error_mongo': error_mongo})


def probar_conexion_mongo(request):
    """
    Ejecuta pruebas de persistencia híbrida en MongoDB:
    1. Inserción de un registro de auditoría (Camino feliz).
    2. Consulta con filtros inexistentes o valores nulos (Escenario de borde).
    """
    try:
        documento_prueba = {
            "establecimiento": "CESFAM Padre Las Casas",
            "evento": "INGRESO_SOLICITUD_OIRS",
            "folio_relacionado_mysql": 1,
            "detalle_operacion": "Validación de persistencia híbrida MySQL + MongoDB",
            "metadatos_cliente": {
                "navegador": request.META.get('HTTP_USER_AGENT', 'Desconocido')[:50],
                "metodo_http": request.method,
            },
        }

        mongo_id = mongo_db.registrar_log_auditoria(documento_prueba)

        resultado_nulo = mongo_db.consultar_log_por_criterio({
            "folio_relacionado_mysql": 99999,
            "calificacion_global": None,
        })

        respuesta_json = {
            "status": "success",
            "coleccion": "logs_auditoria_oirs",
            "prueba_1_insercion": {
                "mensaje": "Documento NoSQL guardado exitosamente en MongoDB",
                "mongo_id": mongo_id,
            },
            "prueba_2_consulta_nula": {
                "descripcion": "Escenario de borde / consulta con datos nulos o inexistentes",
                "resultado": resultado_nulo,
            },
        }

        return JsonResponse(respuesta_json, json_dumps_params={'ensure_ascii': False, 'indent': 4})

    except Exception as e:
        return JsonResponse({
            "status": "error",
            "mensaje": f"Ocurrió un error en la prueba: {str(e)}",
        }, status=500)