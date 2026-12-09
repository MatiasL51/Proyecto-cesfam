import logging
import os
import smtplib
import ssl
from email.message import EmailMessage

logger = logging.getLogger(__name__)

try:
    from decouple import config as _get_config
except ImportError:
    def _get_config(key, default=None):
        return os.getenv(key, default)


def _parse_bool(valor, default=True) -> bool:
    if isinstance(valor, bool):
        return valor
    if valor is None:
        return default
    return str(valor).strip().lower() in ("1", "true", "yes", "on", "si", "sí")


def obtener_configuracion_smtp() -> dict:
    puerto_raw = _get_config("EMAIL_PORT", default="1025")
    try:
        puerto = int(puerto_raw)
    except (TypeError, ValueError):
        puerto = 1025

    return {
        "host": _get_config("EMAIL_HOST", default="127.0.0.1"),
        "port": puerto,
        "user": _get_config("EMAIL_HOST_USER", default=""),
        "password": _get_config("EMAIL_HOST_PASSWORD", default=""),
        "from_email": _get_config(
            "DEFAULT_FROM_EMAIL",
            default="oirs@saludpadrelascasas.cl",
        ),
        "use_tls": _parse_bool(_get_config("EMAIL_USE_TLS", default="False"), default=False),
        "timeout": 10,
    }


def enviar_correo_smtp(
    destinatario: str,
    asunto: str,
    cuerpo_texto: str,
    cuerpo_html: str | None = None,
) -> tuple[bool, str]:
    """
    Envía un correo electrónico por SMTP usando variables de entorno.
    No levanta excepciones no controladas si falla la red/SMTP en local;
    retorna (True, mensaje) si se envía o (False, detalle) si falla.
    """
    if not destinatario or not destinatario.strip():
        return False, "Destinatario de correo vacío o no válido."

    cfg = obtener_configuracion_smtp()
    msg = EmailMessage()
    msg["Subject"] = asunto
    msg["From"] = cfg["from_email"]
    msg["To"] = destinatario.strip()
    msg.set_content(cuerpo_texto)

    if cuerpo_html:
        msg.add_alternative(cuerpo_html, subtype="html")

    try:
        with smtplib.SMTP(cfg["host"], cfg["port"], timeout=cfg["timeout"]) as servidor:
            if cfg["use_tls"]:
                contexto = ssl.create_default_context()
                servidor.starttls(context=contexto)
            if cfg["user"] and cfg["password"]:
                servidor.login(cfg["user"], cfg["password"])
            servidor.send_message(msg)

        logger.info("Correo SMTP enviado a %s (%s)", destinatario.strip(), asunto)
        return True, "Correo enviado correctamente por SMTP."
    except (OSError, smtplib.SMTPException) as exc:
        detalle = f"Error SMTP ({cfg['host']}:{cfg['port']}): {exc}"
        logger.warning("%s | destinatario=%s", detalle, destinatario.strip())
        return False, detalle


def enviar_notificacion_oirs(
    destinatario: str,
    folio: str,
    estado_actual: str,
    establecimiento: str,
    observacion: str = "",
) -> tuple[bool, str]:
    """
    Construye y envía una notificación estándar de trazabilidad OIRS
    para la red de salud de Padre Las Casas.
    """
    asunto = f"Sistema OIRS Padre Las Casas · Folio {folio} ({estado_actual})"
    cuerpo = (
        "Departamento de Salud Municipal de Padre Las Casas\n"
        "Oficina de Informaciones, Reclamos y Sugerencias (OIRS)\n\n"
        f"Folio: {folio}\n"
        f"Establecimiento: {establecimiento}\n"
        f"Estado actual: {estado_actual}\n"
    )
    if observacion:
        cuerpo += f"Detalle / Observación: {observacion}\n"

    cuerpo += "\nEste mensaje es generado por el sistema de gestión OIRS."
    return enviar_correo_smtp(destinatario=destinatario, asunto=asunto, cuerpo_texto=cuerpo)