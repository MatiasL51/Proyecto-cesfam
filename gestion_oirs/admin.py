from django.contrib import admin

from .models import (
    DerivacionOIRS,
    DocumentoRespaldo,
    Establecimiento,
    PerfilFuncionario,
    SolicitudOIRS,
)


@admin.register(Establecimiento)
class EstablecimientoAdmin(admin.ModelAdmin):
    list_display = ('codigo', 'nombre', 'tipo', 'activo')
    list_filter = ('tipo', 'activo')
    search_fields = ('codigo', 'nombre')


@admin.register(PerfilFuncionario)
class PerfilFuncionarioAdmin(admin.ModelAdmin):
    list_display = ('usuario', 'rut', 'rol', 'establecimiento', 'activo')
    list_filter = ('rol', 'establecimiento', 'activo')
    search_fields = ('usuario__username', 'rut')


@admin.register(SolicitudOIRS)
class SolicitudOIRSAdmin(admin.ModelAdmin):
    list_display = (
        'folio',
        'rut',
        'nombre',
        'apellido_paterno',
        'local_atencion',
        'motivo',
        'estado',
        'fecha_vencimiento',
        'bloqueado',
    )
    list_filter = ('estado', 'motivo', 'local_atencion', 'bloqueado')
    search_fields = ('folio', 'rut', 'nombre', 'apellido_paterno')


@admin.register(DerivacionOIRS)
class DerivacionOIRSAdmin(admin.ModelAdmin):
    list_display = ('solicitud', 'unidad_destino', 'referente_asignado', 'fecha_derivacion')
    search_fields = ('solicitud__folio', 'unidad_destino')


@admin.register(DocumentoRespaldo)
class DocumentoRespaldoAdmin(admin.ModelAdmin):
    list_display = ('solicitud', 'titulo', 'tipo_documento', 'fecha_carga')
    list_filter = ('tipo_documento',)
    search_fields = ('titulo', 'solicitud__folio')