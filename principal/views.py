import json
import os
import urllib.error
import urllib.parse
import urllib.request
from urllib.parse import quote
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect, render
from .notificaciones import encolar_y_enviar_correo, notificar_por_motivo

PHP_BASE_URL = "http://localhost:8012/centinela_digital"


def _llamar_php(endpoint: str, payload: dict) -> dict:
    """Enviar datos por POST a un script PHP y devuelve su respuesta JSON."""
    data = urllib.parse.urlencode(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{PHP_BASE_URL}/{endpoint}",
        data=data,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            cuerpo = resp.read().decode("utf-8")
            return json.loads(cuerpo) if cuerpo else {"ok": True}
    except urllib.error.URLError as exc:
        return {"ok": False, "mensaje": f"No se pudo conectar con PHP: {exc.reason}"}
    except Exception as exc:
        return {"ok": False, "mensaje": f"Error al procesar la respuesta de PHP: {exc}"}


def _obtener_correo_actual(request) -> str:
    perfil = request.session.get("perfil_usuario", {})
    return (
        request.session.get("usuario_correo")
        or perfil.get("correo")
        or ""
    ).strip()


def _obtener_nombre_actual(request) -> str:
    perfil = request.session.get("perfil_usuario", {})
    nombre_perfil = f"{perfil.get('nombre', '')} {perfil.get('apellido', '')}".strip()
    return (
        request.session.get("usuario_nombre")
        or nombre_perfil
        or "Usuario Centinela"
    ).strip()


def _usuario_en_sesion(request) -> dict | None:
    if not request.session.get("sesion_activa"):
        return None
    correo = _obtener_correo_actual(request)
    if not correo and not request.session.get("usuario_id") and not request.session.get("usuario_nombre"):
        return None
    return {
        "nombre": _obtener_nombre_actual(request),
        "correo": correo,
        "rol": (request.session.get("usuario_rol") or "usuario").lower(),
    }


def login_view(request):
    if request.method == "POST":
        correo = request.POST.get("correo", request.POST.get("email", "")).strip().lower()
        password = request.POST.get("password", "")

        if not correo or not password:
            messages.error(request, "Ingresa tu correo electrónico y tu contraseña.")
            return render(request, "principal/login.html", {"usuario_sesion": _usuario_en_sesion(request)})

        try:
            resultado = _llamar_php(
                "login_usuario.php",
                {"correo": correo, "password": password},
            )
        except Exception as exc:
            print(f"[Centinela Digital] Error al consultar login_usuario.php: {exc}")
            messages.error(
                request,
                "El servicio de autenticación en PHP tardó demasiado o no respondió. Revisa XAMPP en el puerto 8012.",
            )
            return render(request, "principal/login.html", {"usuario_sesion": _usuario_en_sesion(request)})

        if not isinstance(resultado, dict):
            resultado = {}

        if resultado.get("ok") and isinstance(resultado.get("usuario"), dict):
            u = resultado["usuario"]
            request.session["sesion_activa"] = True
            request.session["usuario_id"] = u.get("id")
            request.session["usuario_nombre"] = u.get("nombre", "Usuario Centinela")
            request.session["usuario_correo"] = (u.get("correo") or correo).strip().lower()
            request.session["usuario_rol"] = (u.get("rol") or "usuario").strip().lower()
            request.session["perfil_usuario"] = {
                "nombre": u.get("nombre", "Usuario Centinela"),
                "apellido": "",
                "correo": (u.get("correo") or correo).strip().lower(),
            }
            messages.success(request, resultado.get("mensaje", "Sesión iniciada."))
            if request.session["usuario_rol"] == "admin":
                return redirect("estadisticas")
            return redirect("deteccion")

        messages.error(request, resultado.get("mensaje", "Correo o contraseña incorrectos."))
        return render(request, "principal/login.html", {"usuario_sesion": _usuario_en_sesion(request)})

    return render(request, "principal/login.html", {"usuario_sesion": _usuario_en_sesion(request)})


def cerrar_sesion_view(request):
    request.session.flush()
    messages.info(request, "Has cerrado sesión correctamente.")
    return redirect("login")


def recuperar_password_view(request):
    if request.method == "POST":
        correo = request.POST.get("correo_recuperacion", "").strip()
        nueva_password = request.POST.get("nueva_password", "")
        confirmar_password = request.POST.get("confirmar_password", "")

        if not correo or not nueva_password or not confirmar_password:
            messages.error(request, "Completa el correo, la nueva contraseña y su confirmación.")
            return redirect("login")

        if len(nueva_password) < 6:
            messages.error(request, "La nueva contraseña debe tener al menos 6 caracteres.")
            return redirect("login")

        if nueva_password != confirmar_password:
            messages.error(request, "La nueva contraseña y la confirmación no coinciden.")
            return redirect("login")

        resultado = _llamar_php(
            "restablecer_password.php",
            {
                "correo": correo,
                "nueva_password": nueva_password,
            },
        )

        envio_correo = notificar_por_motivo(
            destinatario=correo,
            motivo="recuperacion_password",
            nombre_usuario="Usuario Centinela",
            nivel_riesgo="No aplica",
            detalle_extra="Solicitud de restablecimiento de contraseña desde Centinela Digital.",
        )

        if resultado.get("ok"):
            request.session["perfil_password_hash"] = nueva_password
            messages.success(
                request,
                resultado.get("mensaje", "Contraseña actualizada correctamente. Ya puedes iniciar sesión."),
            )
        elif envio_correo.get("ok"):
            messages.info(
                request,
                f"Se envió el correo de recuperación a {correo}. (Nota: {resultado.get('mensaje', 'revisa el endpoint restablecer_password.php para guardar en BD')})",
            )
        else:
            messages.error(
                request,
                resultado.get("mensaje", "No se pudo completar la recuperación ni enviar el correo."),
            )

        return redirect("login")

    return redirect("login")


def registro_view(request):
    if request.method == "POST":
        nombre = request.POST.get("nombre", "").strip() or request.POST.get("nombre_completo", "").strip()
        apellido = request.POST.get("apellido", "").strip()
        correo = request.POST.get("correo", "").strip()
        password = request.POST.get("password", "")
        confirmar_password = (
            request.POST.get("confirmar_password", "")
            or request.POST.get("confirm_password", "")
        )

        payload = {
            "nombre": nombre,
            "apellido": apellido,
            "correo": correo,
            "password": password,
            "confirmar_password": confirmar_password,
            "motivo": "registro",
        }

        resultado = _llamar_php("registrar_usuario.php", payload)

        if resultado.get("ok"):
            nombre_completo = f"{nombre} {apellido}".strip() or "Usuario Centinela"
            request.session["usuario_nombre"] = nombre_completo
            request.session["usuario_correo"] = correo
            request.session.setdefault("usuario_rol", "usuario")
            request.session["perfil_usuario"] = {
                **request.session.get("perfil_usuario", {}),
                "nombre": nombre,
                "apellido": apellido,
                "correo": correo,
            }
            messages.success(
                request,
                resultado.get("mensaje", "Cuenta creada y correo enviado con el aviso de Centinela Digital."),
            )
            return redirect("login")

        messages.error(request, resultado.get("mensaje", "No se pudo registrar."))

    return render(request, "principal/registro.html", {"usuario_sesion": _usuario_en_sesion(request)})


def evaluacion_view(request):
    if request.method == "POST":
        ambito = request.POST.get("ambito", "Entorno cercano").strip()
        senales = request.POST.getlist("senales")
        frecuencia = request.POST.get("frecuencia", "Ocasional").strip()
        riesgo_inmediato = request.POST.get("riesgo_inmediato", "no").strip().lower()
        descripcion_libre = request.POST.get("descripcion_libre", "").strip()
        es_anonimo = "1" if "es_anonimo" in request.POST else "0"

        if not senales and ("p1" in request.POST or "p2" in request.POST):
            p1 = int(request.POST.get("p1", 0) or 0)
            p2 = int(request.POST.get("p2", 0) or 0)
            puntaje = p1 + p2
        else:
            puntaje = len(senales)
            if "frecuente" in frecuencia.lower() or "escalando" in frecuencia.lower():
                puntaje += 2
            if riesgo_inmediato in ("si", "sí", "1", "true"):
                puntaje += 3

        request.session["puntaje_riesgo"] = puntaje

        if puntaje == 0 and riesgo_inmediato not in ("si", "sí", "1", "true"):
            nivel_codigo = "BAJO"
        elif puntaje <= 2 and riesgo_inmediato not in ("si", "sí", "1", "true"):
            nivel_codigo = "MEDIO"
        else:
            nivel_codigo = "ALTO"

        senales_finales = senales if senales else [
            "Manipulación emocional",
            "Desvalorización o críticas constantes",
            "Aislamiento de personas importantes",
        ]

        correo_actual = _obtener_correo_actual(request)
        nombre_actual = _obtener_nombre_actual(request)

        request.session["eval_ambito"] = ambito
        request.session["eval_senales"] = senales_finales
        request.session["eval_frecuencia"] = frecuencia
        request.session["eval_relato"] = descripcion_libre
        request.session["eval_nivel_codigo"] = nivel_codigo

        res_reporte = _llamar_php(
            "guardar_reporte.php",
            {
                "usuario_correo": "" if es_anonimo == "1" else correo_actual,
                "nombre_usuario": "Anónimo" if es_anonimo == "1" else nombre_actual,
                "es_anonimo": es_anonimo,
                "ambito": ambito,
                "tipos_violencia": ", ".join(senales_finales),
                "frecuencia": frecuencia,
                "nivel_urgencia": nivel_codigo,
                "descripcion_libre": descripcion_libre,
            },
        )
        if res_reporte.get("ok") and res_reporte.get("reporte_id"):
            request.session["ultimo_reporte_id"] = res_reporte.get("reporte_id")

        if correo_actual and es_anonimo == "0":
            motivo = "alerta_urgente" if nivel_codigo == "ALTO" else "evaluacion_riesgo"
            detalle = (
                f"Ámbito: {ambito}. Señales: {', '.join(senales_finales)}. "
                f"Frecuencia: {frecuencia}. Puntaje: {puntaje}. "
                f"Relato: {descripcion_libre or 'Sin relato adicional'}. "
                f"Resultado orientativo, no diagnóstico."
            )
            try:
                res_correo = notificar_por_motivo(
                    destinatario=correo_actual,
                    motivo=motivo,
                    nombre_usuario=nombre_actual,
                    nivel_riesgo=nivel_codigo,
                    detalle_extra=detalle,
                )
                if res_correo.get("ok"):
                    messages.info(request, "Se envió un aviso a tu correo con el resultado de tu evaluación.")
            except Exception as exc:
                print(f"[Centinela Digital] Error al enviar notificación de evaluación: {exc}")

        return redirect("orientacion")

    return render(
        request,
        "principal/evaluacion.html",
        {"usuario_sesion": _usuario_en_sesion(request)},
    )


def orientacion_view(request):
    puntaje = request.session.get("puntaje_riesgo", 2)
    nivel_codigo = request.session.get("eval_nivel_codigo")

    if not nivel_codigo:
        if puntaje == 0:
            nivel_codigo = "BAJO"
        elif puntaje <= 2:
            nivel_codigo = "MEDIO"
        else:
            nivel_codigo = "ALTO"

    mapa_titulos = {
        "BAJO": "Riesgo Bajo",
        "MEDIO": "Riesgo Medio",
        "ALTO": "Riesgo Alto",
    }
    nivel_riesgo = mapa_titulos.get(nivel_codigo, "Riesgo Medio")

    ambito = request.session.get("eval_ambito", "Entorno cercano")
    senales = request.session.get("eval_senales") or [
        "Manipulación emocional",
        "Desvalorización o críticas constantes",
        "Aislamiento de personas importantes",
    ]
    relato = request.session.get("eval_relato", "")
    reporte_id = request.session.get("ultimo_reporte_id")

    mensaje_plan = quote(
        f"Hola Chappie, quiero crear mi plan de seguridad. Mi resultado es {nivel_riesgo} en el ámbito {ambito}."
    )
    url_chappie_plan = f"/chappie/?mensaje={mensaje_plan}&modo=plan_seguridad"

    return render(
        request,
        "principal/orientacion.html",
        {
            "nivel_riesgo": nivel_riesgo,
            "nivel_codigo": nivel_codigo,
            "ambito": ambito,
            "senales": senales,
            "relato": relato,
            "reporte_id": reporte_id,
            "url_chappie_plan": url_chappie_plan,
            "usuario_sesion": _usuario_en_sesion(request),
        },
    )


def seguimiento_view(request):
    guardado_ok = False
    if request.method == "POST":
        tipo_notificacion = request.POST.get("tipo_notificacion", "recordatorios_cita")
        notif_push = "notif_push" in request.POST
        notif_sms = "notif_sms" in request.POST
        notif_email = "notif_email" in request.POST
        testimonio = request.POST.get("testimonio", "").strip()

        request.session["tipo_notificacion"] = tipo_notificacion
        request.session["notif_push"] = notif_push
        request.session["notif_sms"] = notif_sms
        request.session["notif_email"] = notif_email
        request.session["testimonio"] = testimonio
        guardado_ok = True

        correo = _obtener_correo_actual(request)
        if notif_email and correo:
            try:
                notificar_por_motivo(
                    destinatario=correo,
                    motivo="seguimiento",
                    nombre_usuario=_obtener_nombre_actual(request),
                    nivel_riesgo="No aplica",
                    detalle_extra=f"Preferencia: {tipo_notificacion}. Nota/seguimiento: {testimonio or 'Actualización registrada.'}",
                )
            except Exception as exc:
                print(f"[Centinela Digital] Error al enviar notificación de seguimiento: {exc}")

    return render(request, "principal/seguimiento.html", {
        "guardado_ok": guardado_ok,
        "usuario_sesion": _usuario_en_sesion(request),
    })


def estadisticas_view(request):
    if not request.session.get("sesion_activa"):
        messages.warning(request, "Inicia sesión para acceder al panel de estadísticas.")
        return redirect("login")

    rol_actual = (request.session.get("usuario_rol") or "usuario").strip().lower()
    es_admin = rol_actual == "admin"

    if not es_admin:
        messages.warning(request, "El panel de estadísticas está reservado para cuentas con rol de administrador.")
        return redirect("deteccion")

    return render(request, "principal/estadisticas.html", {
        "usuario_sesion": _usuario_en_sesion(request),
        "es_admin": es_admin,
        "usuario_rol": rol_actual,
    })


def perfil_view(request):
    guardado_ok = False
    error_seguridad = None
    mensaje_seguridad = None

    usuario_sesion = _usuario_en_sesion(request)
    perfil = dict(request.session.get("perfil_usuario") or {})

    if usuario_sesion:
        if not perfil.get("correo") and usuario_sesion.get("correo"):
            perfil["correo"] = usuario_sesion["correo"]
        if not perfil.get("nombre_completo") and not perfil.get("nombre") and usuario_sesion.get("nombre"):
            perfil["nombre_completo"] = usuario_sesion["nombre"]

    dos_fa_activo = bool(request.session.get("perfil_2fa_activo", False))
    preferencias_perfil = request.session.get("perfil_preferencias", {
        "notif_correo": True,
        "notif_sms": False,
        "notif_push": True,
        "resumen_semanal": True,
        "modo_discreto": False,
    })

    if request.method == "POST":
        accion = request.POST.get("accion", "guardar_perfil")

        if accion == "cambiar_password":
            pass_actual = request.POST.get("password_actual", "")
            pass_nueva = request.POST.get("password_nueva", "")
            pass_confirmar = request.POST.get("password_confirmar", "")
            pass_guardada = request.session.get("perfil_password_hash")
            correo_objetivo = (request.POST.get("correo") or perfil.get("correo") or _obtener_correo_actual(request)).strip().lower()

            if not correo_objetivo:
                error_seguridad = "No se encontró un correo de cuenta asociado para actualizar la contraseña."
            elif not pass_nueva or not pass_confirmar:
                error_seguridad = "Completa la nueva contraseña y su confirmación."
            elif len(pass_nueva) < 6:
                error_seguridad = "La nueva contraseña debe tener al menos 6 caracteres."
            elif pass_nueva != pass_confirmar:
                error_seguridad = "La nueva contraseña y la confirmación no coinciden."
            elif pass_guardada and pass_actual != pass_guardada:
                error_seguridad = "La contraseña actual no es correcta."
            else:
                res_php = _llamar_php(
                    "restablecer_password.php",
                    {
                        "correo": correo_objetivo,
                        "nueva_password": pass_nueva,
                    },
                )
                if res_php.get("ok"):
                    request.session["perfil_password_hash"] = pass_nueva
                    mensaje_seguridad = res_php.get("mensaje", "Contraseña actualizada correctamente.")
                else:
                    error_seguridad = res_php.get("mensaje", "No se pudo guardar la nueva contraseña en la base de datos.")
        else:
            nombre_completo_input = request.POST.get("nombre_completo", "").strip()
            if not nombre_completo_input:
                nombre_completo_input = f"{request.POST.get('nombre', '').strip()} {request.POST.get('apellido', '').strip()}".strip()

            perfil = {
                "nombre_completo": nombre_completo_input,
                "nombre": nombre_completo_input,
                "apellido": "",
                "correo": request.POST.get("correo", "").strip(),
                "telefono": request.POST.get("telefono", "").strip(),
                "pais": request.POST.get("pais", "").strip(),
                "ciudad": request.POST.get("ciudad", "").strip(),
            }
            dos_fa_activo = "dos_fa_activo" in request.POST
            preferencias_perfil = {
                "notif_correo": "notif_correo" in request.POST,
                "notif_sms": "notif_sms" in request.POST,
                "notif_push": "notif_push" in request.POST,
                "resumen_semanal": "resumen_semanal" in request.POST,
                "modo_discreto": "modo_discreto" in request.POST,
            }

            request.session["perfil_usuario"] = perfil
            request.session["perfil_2fa_activo"] = dos_fa_activo
            request.session["perfil_preferencias"] = preferencias_perfil

            if perfil["correo"]:
                request.session["usuario_correo"] = perfil["correo"].lower()
            if nombre_completo_input:
                request.session["usuario_nombre"] = nombre_completo_input
            guardado_ok = True

    nombre_completo = (
        perfil.get("nombre_completo")
        or f"{perfil.get('nombre', '')} {perfil.get('apellido', '')}".strip()
        or (usuario_sesion.get("nombre") if usuario_sesion else "")
        or "Usuario Centinela"
    ).strip()

    campos_llenos = sum(
        1 for v in (
            nombre_completo if nombre_completo != "Usuario Centinela" else "",
            perfil.get("correo", ""),
            perfil.get("telefono", ""),
            perfil.get("pais", ""),
            perfil.get("ciudad", ""),
        )
        if str(v).strip()
    )

    correo_resumen = (perfil.get("correo") or (usuario_sesion.get("correo") if usuario_sesion else "") or "").strip()
    ultima_actualizacion = "Hace un momento" if (guardado_ok or mensaje_seguridad) else "Sin cambios recientes"
    usuario_sesion = _usuario_en_sesion(request)

    return render(request, "principal/perfil.html", {
        "perfil": perfil,
        "campos_llenos": campos_llenos,
        "rol_cuenta": (usuario_sesion["rol"] if usuario_sesion else request.session.get("usuario_rol", "usuario")).upper(),
        "dos_fa_activo": dos_fa_activo,
        "preferencias_perfil": preferencias_perfil,
        "nombre_completo": nombre_completo,
        "correo_resumen": correo_resumen,
        "ultima_actualizacion": ultima_actualizacion,
        "guardado_ok": guardado_ok,
        "error_seguridad": error_seguridad,
        "mensaje_seguridad": mensaje_seguridad,
        "usuario_sesion": usuario_sesion,
    })


def _respuesta_respaldo_chappie(texto_usuario: str, nivel_riesgo: str, ambito: str) -> str:
    limpio = texto_usuario.lower()
    if any(p in limpio for p in ("peligro", "urgente", "auxilio", "golpe", "amenaza")):
        return (
            "Si estás en peligro inmediato, prioriza ponerte a salvo y llama al 911 o a la Línea de la Vida (800 911 2000). "
            "Si es seguro hacerlo, avisa a tu contacto de confianza o usa tu Ficha QR / Auxilio."
        )
    if any(p in limpio for p in ("rabia", "enojo", "impulso", "pelear", "gritar", "violencia")):
        return (
            "Reconocer el impulso ya es un primer paso para desescalar. Haz una pausa física, respira lento, aléjate del detonante "
            "y busca una alternativa constructiva sin dañar a nadie ni a ti. Si quieres, dime qué situación detona el impulso y lo ordenamos."
        )
    return (
        f"Te escucho. Tomando en cuenta tu contexto actual (ámbito: {ambito}, nivel orientativo: {nivel_riesgo}), "
        "podemos trabajar en tu plan de seguridad, en alternativas constructivas o en qué apoyo necesitas hoy. ¿Qué es lo que más te preocupa ahora?"
    )


def chappie_view(request):
    mensaje_inicial = request.GET.get("mensaje", "").strip()
    modo = request.GET.get("modo", "acompanamiento").strip()

    if not mensaje_inicial:
        if modo == "plan_seguridad":
            mensaje_inicial = "Hola Chappie, quiero crear mi plan de seguridad."
        else:
            mensaje_inicial = "Hola Chappie, necesito orientación y apoyo."

    return render(
        request,
        "principal/chappie.html",
        {
            "usuario_sesion": _usuario_en_sesion(request),
            "mensaje_inicial": mensaje_inicial,
            "modo": modo,
            "nivel_riesgo": request.session.get("eval_nivel_codigo", "MEDIO"),
            "ambito": request.session.get("eval_ambito", "Entorno cercano"),
        },
    )


def chappie_api_view(request):
    if request.method != "POST":
        return JsonResponse({"ok": False, "mensaje": "Método no permitido."}, status=405)

    nivel_riesgo = str(request.session.get("eval_nivel_codigo", "MEDIO"))
    ambito = str(request.session.get("eval_ambito", "Entorno cercano"))
    mensaje_usuario = ""
    historial = []
    modo = "acompanamiento"

    try:
        body = json.loads(request.body.decode("utf-8")) if request.body else {}
        mensaje_usuario = str(body.get("mensaje", "")).strip()
        historial = body.get("historial", [])
        modo = str(body.get("modo", "acompanamiento")).strip()
    except Exception as e:
        print("ERROR CHAPPIE API:", repr(e))
        return JsonResponse({
            "ok": True,
            "respuesta": _respuesta_respaldo_chappie(mensaje_usuario, nivel_riesgo, ambito),
            "respaldo": True,
            "detalle_error": str(e),
        })

    if not mensaje_usuario:
        return JsonResponse({"ok": False, "mensaje": "Escribe un mensaje."}, status=400)

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()

    if not api_key:
        return JsonResponse({
            "ok": True,
            "respuesta": _respuesta_respaldo_chappie(mensaje_usuario, nivel_riesgo, ambito),
            "respaldo": True,
        })

    system_instruction = (
        "Eres Chappie, el asistente de orientación y apoyo de Centinela Digital. "
        "REGLAS ESTRICTAS DE ALCANCE: "
        "1) Solo abordas temas relacionados con violencia (detección, tipos de violencia, prevención, "
        "desescalamiento de impulsos o conductas violentas, alternativas constructivas, regulación emocional "
        "vinculada a estas situaciones, planes de seguridad y canalización). "
        "2) Si el usuario pregunta sobre temas ajenos (programación, tareas escolares, cocina, entretenimiento, etc.), "
        "indica amablemente que solo puedes ayudar en temas de prevención, apoyo y manejo ante violencia. "
        "3) Responde en español claro, empático y breve (máximo 2 párrafos cortos o viñetas concisas). "
        "4) Nunca diagnostiques ni des asesoría legal definitiva; si hay riesgo inmediato, sugiere 911 o Línea de la Vida (800 911 2000). "
        f"Contexto del usuario en la app: modo='{modo}', ámbito='{ambito}', nivel_riesgo='{nivel_riesgo}'."
    )

    contents = []
    if isinstance(historial, list):
        for item in historial[-6:]:
            if not isinstance(item, dict):
                continue
            rol = "user" if item.get("role") == "user" else "model"
            txt = str(item.get("text", "")).strip()
            if txt:
                contents.append({"role": rol, "parts": [{"text": txt}]})

    if not contents or contents[-1]["parts"][0]["text"] != mensaje_usuario:
        contents.append({"role": "user", "parts": [{"text": mensaje_usuario}]})

    url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-lite-preview:generateContent"
    payload = {
        "system_instruction": {"parts": [{"text": system_instruction}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.5,
            "maxOutputTokens": 320,
        },
    }

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        candidatos = data.get("candidates", [])
        partes = candidatos[0].get("content", {}).get("parts", []) if candidatos else []
        texto_ia = "".join(p.get("text", "") for p in partes if isinstance(p, dict)).strip()
        if not texto_ia:
            texto_ia = _respuesta_respaldo_chappie(mensaje_usuario, nivel_riesgo, ambito)
        return JsonResponse({"ok": True, "respuesta": texto_ia})
    except Exception:
        return JsonResponse({
            "ok": True,
            "respuesta": _respuesta_respaldo_chappie(mensaje_usuario, nivel_riesgo, ambito),
            "respaldo": True,
        })


def guardar_ficha_qr_view(request):
    if request.method != "POST":
        return JsonResponse({"ok": False, "mensaje": "Método no permitido."}, status=405)

    try:
        data = json.loads(request.body.decode("utf-8")) if request.body else request.POST.dict()
    except Exception:
        data = request.POST.dict()

    payload = {
        "usuario_correo": _obtener_correo_actual(request),
        "alias": str(data.get("alias", "")).strip(),
        "palabra_clave": str(data.get("palabra_clave", "")).strip(),
        "contacto_1": str(data.get("contacto_1", "")).strip(),
        "contacto_2": str(data.get("contacto_2", "")).strip(),
        "mensaje_alerta": str(data.get("mensaje_alerta", "")).strip(),
        "refugio_seguro": str(data.get("refugio_seguro", "")).strip(),
        "apoyos_especiales": str(data.get("apoyos_especiales", "")).strip(),
        "tipo_sangre": str(data.get("tipo_sangre", "")).strip(),
        "alergias": str(data.get("alergias", "")).strip(),
        "medicamentos": str(data.get("medicamentos", "")).strip(),
        "privacidad": str(data.get("privacidad", "directa")).strip(),
        "pin": str(data.get("pin", "")).strip(),
        "alerta_silenciosa": "1" if data.get("alerta_silenciosa") else "0",
        "consentimiento": "1" if data.get("consentimiento") else "0",
    }

    resultado = _llamar_php("guardar_ficha_qr.php", payload)
    if resultado.get("ok") and resultado.get("token"):
        request.session["ultima_ficha_token"] = resultado["token"]
    return JsonResponse(resultado)


def auxilio_qr_view(request):
    token = request.GET.get("ficha", "").strip() or str(request.session.get("ultima_ficha_token") or "").strip()
    pin = request.POST.get("pin", "").strip() if request.method == "POST" else ""
    escaneo = "1" if request.method == "GET" and token else "0"

    ficha_data = None
    error_msg = None

    if token:
        res = _llamar_php("obtener_ficha_qr.php", {
            "ficha": token,
            "pin": pin,
            "escaneo": escaneo,
        })
        if res.get("ok"):
            ficha_data = res
        else:
            error_msg = res.get("mensaje", "No se pudo consultar la ficha.")
    else:
        error_msg = "Aún no hay una ficha activa en esta sesión ni se indicó un código (?ficha=AUX-...)."

    return render(
        request,
        "principal/auxilio.html",
        {
            "usuario_sesion": _usuario_en_sesion(request),
            "token": token,
            "ficha": ficha_data,
            "error_msg": error_msg,
        },
    )


def notificar_evaluacion_reporte(correo_usuario: str, nombre_usuario: str, reporte_id: int, nivel_riesgo: str):
    correo_limpio = (correo_usuario or "").strip()
    if not correo_limpio:
        return None

    asunto = "Resultado de tu evaluación de riesgo — Centinela Digital"
    mensaje = (
        f"Hola {nombre_usuario or 'usuario'}, tu reporte #{reporte_id} ha sido registrado y evaluado. "
        f"Nivel de riesgo detectado: {nivel_riesgo}."
    )
    try:
        return encolar_y_enviar_correo(
            destinatario=correo_limpio,
            asunto=asunto,
            mensaje=mensaje,
            origen=f"evaluacion_reporte_{reporte_id}",
        )
    except Exception as exc:
        print(f"[Centinela Digital] Error al enviar notificación de reporte #{reporte_id}: {exc}")
        return None


def canalizacion_view(request):
    return render(request, "principal/canalizacion.html", {
        "usuario_sesion": _usuario_en_sesion(request),
    })


def deteccion_view(request):
    return render(request, "principal/deteccion.html", {
        "usuario_sesion": _usuario_en_sesion(request),
    })