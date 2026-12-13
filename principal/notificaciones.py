import json
import urllib.error
import urllib.request
from django.core.mail import send_mail
from django.conf import settings

PHP_CORREOS_URL = "http://localhost/centinela_php/registrar_correo.php"
PHP_BASE_URL = "http://localhost/centinela_php"
REGISTRAR_CORREO_URL = f"{PHP_BASE_URL}/registrar_correo.php"
ENVIAR_PENDIENTES_URL = f"{PHP_BASE_URL}/enviar_pendientes.php"


def registrar_en_php(destinatario: str, asunto: str, mensaje: str, estado: str, error_detalle: str | None = None):
    payload = {
        "destinatario": destinatario,
        "asunto": asunto,
        "mensaje": mensaje,
        "estado": estado,
        "error_detalle": error_detalle,
        "origen": "django_notificaciones",
    }
    req = urllib.request.Request(
        PHP_CORREOS_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        return {"ok": False, "error": str(exc)}


def enviar_y_registrar_correo(destinatario: str, asunto: str, mensaje: str) -> dict:
    try:
        enviados = send_mail(
            subject=asunto,
            message=mensaje,
            from_email=getattr(settings, "DEFAULT_FROM_EMAIL", None),
            recipient_list=[destinatario],
            fail_silently=False,
        )
        estado = "enviado" if enviados > 0 else "error"
        error_detalle = None if enviados > 0 else "send_mail devolvió 0 mensajes enviados"
    except Exception as exc:
        estado = "error"
        error_detalle = str(exc)

    log_php = registrar_en_php(destinatario, asunto, mensaje, estado, error_detalle)
    return {
        "estado": estado,
        "error": error_detalle,
        "php_log": log_php,
    }
def _post_json(url: str, payload: dict, timeout: int = 8) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        return {"ok": False, "error": str(exc)}


def _get_json(url: str, timeout: int = 15) -> dict:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        return {"ok": False, "error": str(exc)}


def encolar_y_enviar_correo(destinatario: str, asunto: str, mensaje: str, origen: str = "django_notificaciones") -> dict:
    registro = _post_json(
        REGISTRAR_CORREO_URL,
        {
            "destinatario": destinatario,
            "asunto": asunto,
            "mensaje": mensaje,
            "estado": "pendiente",
            "origen": origen,
        },
    )

    if not registro.get("ok") or not registro.get("id"):
        return {
            "ok": False,
            "etapa": "registro",
            "registro": registro,
            "envio": None,
        }

    correo_id = int(registro["id"])
    query = urllib.parse.urlencode({"id": correo_id})
    envio = _get_json(f"{ENVIAR_PENDIENTES_URL}?{query}")

    return {
        "ok": bool(envio.get("ok")) and envio.get("enviados", 0) > 0,
        "id": correo_id,
        "registro": registro,
        "envio": envio,
    }