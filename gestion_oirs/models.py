from datetime import timedelta
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


def sumar_dias_habiles(fecha_inicio, dias_habiles=15):
    """Suma días hábiles (lunes a viernes) a una fecha y hora dada."""
    fecha_actual = fecha_inicio
    dias_agregados = 0
    while dias_agregados < dias_habiles:
        fecha_actual += timedelta(days=1)
        if fecha_actual.weekday() < 5:  # 0=Lunes ... 4=Viernes
            dias_agregados += 1
    return fecha_actual


class Establecimiento(models.Model):
    """Red asistencial municipal de Padre Las Casas (Vista 4)."""
    TIPO_CHOICES = [
        ('cesfam', 'CESFAM'),
        ('cecosf', 'CECOSF'),
        ('posta_rural', 'Posta de Salud Rural'),
    ]

    codigo = models.CharField(max_length=30, unique=True)
    nombre = models.CharField(max_length=120)
    tipo = models.CharField(max_length=20, choices=TIPO_CHOICES, default='cesfam')
    direccion = models.CharField(max_length=200, blank=True)
    activo = models.BooleanField(default=True)

    class Meta:
        verbose_name = 'Establecimiento de Salud'
        verbose_name_plural = 'Establecimientos de Salud'
        ordering = ['nombre']

    def __str__(self):
        return f"{self.nombre} ({self.get_tipo_display()})"


class PerfilFuncionario(models.Model):
    """Control de acceso por los 5 perfiles operacionales del sistema (Vistas 1, 3, 4 y 12)."""
    ROL_CHOICES = [
        ('administrador', 'Administrador'),
        ('encargado_oirs', 'Encargado OIRS'),
        ('digitador_administrativo', 'Digitador/Administrativo'),
        ('referente_tecnico', 'Referente Técnico de CESFAM'),
        ('direccion_consulta', 'Dirección/Consulta'),
    ]

    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='perfil_funcionario',
    )
    rut = models.CharField(max_length=12, unique=True)
    rol = models.CharField(max_length=30, choices=ROL_CHOICES, default='digitador_administrativo')
    establecimiento = models.ForeignKey(
        Establecimiento,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='funcionarios',
    )
    unidad_cargo = models.CharField(max_length=100, blank=True)
    activo = models.BooleanField(default=True)

    class Meta:
        verbose_name = 'Perfil de Funcionario'
        verbose_name_plural = 'Perfiles de Funcionarios'

    def __str__(self):
        return f"{self.usuario.get_full_name() or self.usuario.username} - {self.get_rol_display()}"


class SolicitudOIRS(models.Model):
    """Núcleo de recepción, seguimiento y cierre OIRS (Vistas 5, 6 y 7)."""
    LOCAL_CHOICES = [
        ('cesfam_padre_las_casas', 'CESFAM Padre Las Casas'),
        ('cesfam_conunhueno', 'CESFAM Conunhueno'),
        ('cesfam_las_colinas', 'CESFAM Las Colinas'),
        ('cecosf_metrenco', 'CECOSF Metrenco'),
        ('posta_rural', 'Posta de Salud Rural'),
    ]

    MOTIVO_CHOICES = [
        ('consulta', 'Consulta'),
        ('reclamo', 'Reclamo'),
        ('sugerencia', 'Sugerencia'),
        ('felicitacion', 'Felicitación / Satisfacción'),
        ('solicitud_informacion', 'Solicitud de Información'),
    ]

    ESTADO_CHOICES = [
        ('ingresada', 'Ingresada'),
        ('en_analisis', 'En Análisis'),
        ('derivada', 'Derivada'),
        ('respondida', 'Respondida'),
        ('cerrada', 'Cerrada'),
    ]

    MEDIO_NOTIFICACION_CHOICES = [
        ('correo_electronico', 'Correo Electrónico Formal'),
        ('carta_certificada', 'Carta Certificada del Centro de Salud'),
        ('retiro_presencial', 'Retiro Presencial'),
    ]

    folio = models.CharField(max_length=25, unique=True, blank=True, null=True)
    nombre = models.CharField(max_length=100)
    apellido_paterno = models.CharField(max_length=100)
    apellido_materno = models.CharField(max_length=100)
    rut = models.CharField(max_length=12)
    local_atencion = models.CharField(max_length=50, choices=LOCAL_CHOICES)
    establecimiento = models.ForeignKey(
        Establecimiento,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='solicitudes',
    )
    motivo = models.CharField(max_length=30, choices=MOTIVO_CHOICES)
    detalle = models.TextField(max_length=500)
    correo_electronico = models.EmailField()

    estado = models.CharField(max_length=20, choices=ESTADO_CHOICES, default='ingresada')
    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='solicitudes_registradas',
    )

    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_vencimiento = models.DateTimeField(blank=True, null=True)

    # Campos de emisión de respuesta y cierre inmutable (Vista 7)
    respuesta_oficial = models.TextField(blank=True)
    medio_notificacion = models.CharField(
        max_length=30,
        choices=MEDIO_NOTIFICACION_CHOICES,
        blank=True,
    )
    respondido_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='solicitudes_respondidas',
    )
    fecha_cierre = models.DateTimeField(blank=True, null=True)
    bloqueado = models.BooleanField(default=False)

    class Meta:
        verbose_name = 'Solicitud OIRS'
        verbose_name_plural = 'Solicitudes OIRS'
        ordering = ['-fecha_creacion']

    def clean(self):
        # Impide modificar el contenido una vez emitido el cierre oficial (Vista 7)
        if self.pk:
            anterior = SolicitudOIRS.objects.filter(pk=self.pk).first()
            if anterior and anterior.bloqueado:
                raise ValidationError(
                    'Esta solicitud OIRS se encuentra cerrada y bloqueada para edición por auditoría.'
                )

    def save(self, *args, **kwargs):
        es_nuevo = self.pk is None

        # Si el estado pasa a cerrada, activa bloqueo y marca fecha de cierre
        if self.estado == 'cerrada' and not self.bloqueado:
            self.bloqueado = True
            if not self.fecha_cierre:
                self.fecha_cierre = timezone.now()

        super().save(*args, **kwargs)

        campos_actualizar = []

        # Genera folio único automático tras obtener el ID en MySQL (Vista 5)
        if es_nuevo and not self.folio:
            anio = self.fecha_creacion.year if self.fecha_creacion else timezone.now().year
            self.folio = f"OIRS-{anio}-{self.pk:05d}"
            campos_actualizar.append('folio')

        # Calcula el plazo normativo de 15 días hábiles (Vista 5)
        if not self.fecha_vencimiento and self.fecha_creacion:
            self.fecha_vencimiento = sumar_dias_habiles(self.fecha_creacion, 15)
            campos_actualizar.append('fecha_vencimiento')

        if campos_actualizar:
            super().save(update_fields=campos_actualizar)

    @property
    def dias_habiles_restantes(self):
        """Calcula días hábiles restantes para la semaforización de la bandeja (Vista 6)."""
        if not self.fecha_vencimiento or self.estado == 'cerrada':
            return 0
        ahora = timezone.now()
        if ahora >= self.fecha_vencimiento:
            return 0
        dias = 0
        cursor = ahora
        while cursor.date() < self.fecha_vencimiento.date():
            cursor += timedelta(days=1)
            if cursor.weekday() < 5:
                dias += 1
        return dias

    @property
    def semaforo_plazo(self):
        """Devuelve el estado visual de alerta según días hábiles restantes (Vista 6)."""
        if self.estado == 'cerrada':
            return 'cerrado'
        restantes = self.dias_habiles_restantes
        if restantes <= 3:
            return 'rojo'      # Urgente / próximo a vencer
        if restantes <= 7:
            return 'amarillo'  # Atención preventiva
        return 'verde'         # Dentro de plazo normal

    def __str__(self):
        identificador = self.folio or f"ID-{self.pk}"
        return f"{identificador} | {self.rut} - {self.get_motivo_display()}"


class DerivacionOIRS(models.Model):
    """Historial de movimientos y derivaciones internas entre unidades/jefaturas (Vista 6)."""
    solicitud = models.ForeignKey(
        SolicitudOIRS,
        on_delete=models.CASCADE,
        related_name='derivaciones',
    )
    unidad_destino = models.CharField(max_length=120)
    derivado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='derivaciones_realizadas',
    )
    referente_asignado = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='derivaciones_recibidas',
    )
    observacion = models.TextField()
    fecha_derivacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Derivación OIRS'
        verbose_name_plural = 'Derivaciones OIRS'
        ordering = ['-fecha_derivacion']

    def __str__(self):
        return f"Derivación {self.solicitud.folio} -> {self.unidad_destino}"


class DocumentoRespaldo(models.Model):
    """Digitalización y respaldo documental asociado a un folio OIRS (Vista 8)."""
    TIPO_DOCUMENTO_CHOICES = [
        ('formulario_papel', 'Formulario OIRS Firmado en Papel'),
        ('oficio_respuesta', 'Oficio de Respuesta'),
        ('respaldo_clinico', 'Respaldo Clínico'),
        ('respaldo_administrativo', 'Respaldo Administrativo'),
    ]

    solicitud = models.ForeignKey(
        SolicitudOIRS,
        on_delete=models.CASCADE,
        related_name='documentos',
    )
    tipo_documento = models.CharField(max_length=30, choices=TIPO_DOCUMENTO_CHOICES)
    titulo = models.CharField(max_length=150)
    archivo = models.FileField(upload_to='respaldos_oirs/%Y/%m/')
    subido_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    fecha_carga = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Documento de Respaldo'
        verbose_name_plural = 'Documentos de Respaldo'
        ordering = ['-fecha_carga']

    def __str__(self):
        return f"{self.solicitud.folio} - {self.titulo}"