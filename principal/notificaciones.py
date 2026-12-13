import json
import urllib.error
import urllib.parse
import urllib.request

PHP_BASE_URL = "http://localhost:8012/centinela_digital"
REGISTRAR_CORREO_URL = f"{PHP_BASE_URL}/registrar_correo.php"
ENVIAR_PENDIENTES_URL = f"{PHP_BASE_URL}/enviar_pendientes.php"


def _post_json(url: str, payload: dict, timeout: int = 8) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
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


def construir_contenido_motivo(
    motivo: str,
    nombre_usuario: str = "Usuario Centinela",
    nivel_riesgo: str = "No aplica",
    detalle_extra: str = "",
) -> tuple[str, str]:
    motivo_limpio = (motivo or "seguimiento").strip()
    nombre_limpio = (nombre_usuario or "Usuario Centinela").strip()
    nivel_limpio = (nivel_riesgo or "No aplica").strip()
    detalle_limpio = (detalle_extra or "").strip()

    if motivo_limpio == "registro":
        asunto = "Bienvenido/a a Centinela Digital"
        mensaje = f"Hola {nombre_limpio}, tu cuenta en Centinela Digital ha sido registrada correctamente."
    elif motivo_limpio == "alerta_urgente":
        asunto = "Aviso prioritario — Evaluación de Riesgo Alto"
        mensaje = (
            f"Hola {nombre_limpio}, tu evaluación registró nivel ALTO. "
            "Te recomendamos buscar apoyo inmediato o contactar una línea de atención confidencial."
        )
    elif motivo_limpio == "evaluacion_riesgo":
        asunto = "Resultado de tu evaluación de riesgo — Centinela Digital"
        mensaje = (
            f"Hola {nombre_limpio}, tu evaluación registró nivel {nivel_limpio}. "
            "Este resultado es orientativo y no sustituye una valoración profesional."
        )
    elif motivo_limpio == "recuperacion_password":
        asunto = "Recuperación de contraseña — Centinela Digital"
        mensaje = (
            f"Hola {nombre_limpio}, recibimos una solicitud para recuperar o restablecer el acceso "
            "a tu cuenta en Centinela Digital. Si tú no solicitaste este cambio, ignora este mensaje."
        )    
    else:
        asunto = "Actualización de seguimiento — Centinela Digital"
        mensaje = f"Hola {nombre_limpio}, se ha registrado una actualización en tu seguimiento."

    extras = []
    if nivel_limpio and nivel_limpio != "No aplica":
        extras.append(f"Nivel de riesgo: {nivel_limpio}")
    if detalle_extra and detalle_limpio:
        extras.append(f"Detalle: {detalle_limpio}")

    if extras:
        mensaje = f"{mensaje} ({' | '.join(extras)})"

    return asunto, mensaje


def encolar_y_enviar_correo(
    destinatario: str,
    asunto: str,
    mensaje: str,
    origen: str = "django_notificaciones",
) -> dict:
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


def notificar_por_motivo(
    destinatario: str,
    motivo: str,
    nombre_usuario: str = "Usuario Centinela",
    nivel_riesgo: str = "No aplica",
    detalle_extra: str = "",
) -> dict:
    asunto, mensaje = construir_contenido_motivo(
        motivo=motivo,
        nombre_usuario=nombre_usuario,
        nivel_riesgo=nivel_riesgo,
        detalle_extra=detalle_extra,
    )
    return encolar_y_enviar_correo(
        destinatario=destinatario,
        asunto=asunto,
        mensaje=mensaje,
        origen=f"motivo_{motivo}",
    )


def enviar_y_registrar_correo(
    destinatario: str,
    asunto: str,
    mensaje: str,
    origen: str = "django_notificaciones",
) -> dict:
    return encolar_y_enviar_correo(destinatario, asunto, mensaje, origen=origen)