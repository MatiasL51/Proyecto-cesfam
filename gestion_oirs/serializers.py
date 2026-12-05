from rest_framework import serializers

from .models import (
    DerivacionOIRS,
    DocumentoRespaldo,
    SolicitudOIRS,
)


class SolicitudOIRSSerializer(serializers.ModelSerializer):
    """Serializador principal de solicitudes OIRS para la API REST."""

    estado_display = serializers.CharField(source='get_estado_display', read_only=True)
    local_atencion_display = serializers.CharField(
        source='get_local_atencion_display', read_only=True
    )
    motivo_display = serializers.CharField(source='get_motivo_display', read_only=True)
    dias_habiles_restantes = serializers.IntegerField(read_only=True)
    semaforo_plazo = serializers.CharField(read_only=True)

    class Meta:
        model = SolicitudOIRS
        fields = [
            'id',
            'folio',
            'nombre',
            'apellido_paterno',
            'apellido_materno',
            'rut',
            'local_atencion',
            'local_atencion_display',
            'motivo',
            'motivo_display',
            'detalle',
            'correo_electronico',
            'estado',
            'estado_display',
            'fecha_creacion',
            'fecha_vencimiento',
            'dias_habiles_restantes',
            'semaforo_plazo',
            'respuesta_oficial',
            'medio_notificacion',
            'fecha_cierre',
            'bloqueado',
        ]
        read_only_fields = [
            'id',
            'folio',
            'fecha_creacion',
            'fecha_vencimiento',
            'fecha_cierre',
            'bloqueado',
        ]

    def validate_detalle(self, value):
        if len(value) > 500:
            raise serializers.ValidationError("El detalle no puede superar los 500 caracteres.")
        return value

    def validate(self, attrs):
        if self.instance and getattr(self.instance, 'bloqueado', False):
            raise serializers.ValidationError(
                "Esta solicitud OIRS se encuentra cerrada y bloqueada para edición por auditoría."
            )
        return attrs


class DerivacionOIRSSerializer(serializers.ModelSerializer):
    """Serializador para el historial de derivaciones internas (Vista 6)."""

    class Meta:
        model = DerivacionOIRS
        fields = [
            'id',
            'solicitud',
            'unidad_destino',
            'derivado_por',
            'referente_asignado',
            'observacion',
            'fecha_derivacion',
        ]
        read_only_fields = ['id', 'derivado_por', 'fecha_derivacion']


class DocumentoRespaldoSerializer(serializers.ModelSerializer):
    """Serializador para documentos digitalizados asociados a un folio (Vista 8)."""

    class Meta:
        model = DocumentoRespaldo
        fields = [
            'id',
            'solicitud',
            'tipo_documento',
            'titulo',
            'archivo',
            'subido_por',
            'fecha_carga',
        ]
        read_only_fields = ['id', 'subido_por', 'fecha_carga']


class EncuestaSatisfaccionSerializer(serializers.Serializer):
    """Serializador para validación JSON de encuestas anónimas de satisfacción (Vista 9)."""

    establecimiento = serializers.ChoiceField(choices=SolicitudOIRS.LOCAL_CHOICES)
    tiempo_espera = serializers.IntegerField(min_value=1, max_value=5)
    trato_recibido = serializers.IntegerField(min_value=1, max_value=5)
    resolutividad = serializers.IntegerField(min_value=1, max_value=5)
    comentario_opcional = serializers.CharField(
        max_length=300, required=False, allow_blank=True
    )