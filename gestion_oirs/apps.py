from pathlib import Path
from django.apps import AppConfig


class GestionOirsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'gestion_oirs'

    def ready(self):
        from .notificaciones.servidor_smtp_local import iniciar_servidor_smtp_local
        ruta_log = Path(__file__).resolve().parent.parent / "logs_smtp_local.txt"
        iniciar_servidor_smtp_local(host="127.0.0.1", port=1025, archivo_log=ruta_log)