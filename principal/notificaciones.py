import requests

URL_NOTIFICACION_PHP = "http://localhost:8012/centinela_digital/enviar_notificacion.php"


def notificar_por_php(
    destinatario: str,
    nombre_usuario: str,
    motivo: str,
    nivel_riesgo: str = "No aplica",
    detalle_extra: str = "",
) -> dict:
    """
    Envía los datos de la notificación al script en PHP para que se guarde
    en la base de datos y se despache el correo con el logo embebido.
    """
    payload = {
        "destinatario": destinatario,
        "nombre_usuario": nombre_usuario,
        "motivo": motivo,
        "nivel_riesgo": nivel_riesgo,
        "detalle_extra": detalle_extra,
    }

    try:
        resp = requests.post(URL_NOTIFICACION_PHP, data=payload, timeout=15)
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException as exc:
        return {
            "ok": False,
            "error": f"No se pudo contactar al servicio PHP ({URL_NOTIFICACION_PHP}): {exc}",
        }
    except ValueError:
        return {
            "ok": False,
            "error": "El script PHP respondió, pero no devolvió un JSON válido.",
        }