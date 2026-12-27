import hmac
import logging
import secrets

from flask import Blueprint, abort, render_template, request, session
from db import get_db_connection
from dorsales_masivos import cargar_datos, huella, preparar_plan, validar_filtros
from layout import layout

bp = Blueprint("dorsales", __name__)


def coincide_firma(valor, esperado):
    return hmac.compare_digest(valor.encode("utf-8"), esperado.encode("utf-8"))


@bp.route("/evento/<int:evento_id>/dorsales/masiva", methods=["GET", "POST"])
def asignacion_masiva(evento_id):
    org = session.get("organizador_id")
    if not org:
        abort(403)
    if "dorsales_csrf" not in session:
        session["dorsales_csrf"] = secrets.token_urlsafe(32)
    if request.method == "POST" and not coincide_firma(
        request.form.get("csrf", ""), session["dorsales_csrf"]
    ):
        abort(403)
    conn = get_db_connection()
    cur = conn.cursor(dictionary=True)
    filtros = plan = resultado = error = firma = None
    valores = dict(inicial="1", final="9999", distancia="0", orden="nombre",
                   estados=["pagado", "gratis", "bonificado"])
    try:
        conn.start_transaction(isolation_level="READ COMMITTED")
        confirmar = request.method == "POST" and request.form.get("accion") == "confirmar"
        cur.execute("SELECT id, nombre FROM eventos WHERE id=%s AND organizador_id=%s" +
                    (" FOR UPDATE" if confirmar else ""), (evento_id, org))
        evento = cur.fetchone()
        if not evento:
            abort(403)
        cur.execute("SELECT id, nombre FROM distancias WHERE evento_id=%s ORDER BY nombre, id", (evento_id,))
        distancias = cur.fetchall()
        if request.method == "POST":
            valores = dict(inicial=request.form.get("inicial"), final=request.form.get("final"),
                           distancia=request.form.get("distancia"), orden=request.form.get("orden"),
                           estados=request.form.getlist("estados"))
            filtros = validar_filtros(valores)
            if filtros["distancia"] and filtros["distancia"] not in {d["id"] for d in distancias}:
                raise ValueError("La distancia no pertenece al evento.")
            datos = cargar_datos(cur, evento_id, confirmar)
            plan = preparar_plan(datos, filtros)
            firma = huella(plan, filtros, datos)
            if confirmar:
                previa = session.get("dorsales_preview", {})
                if (previa.get("evento") != evento_id
                    or not coincide_firma(previa.get("firma", ""), firma)
                    or not coincide_firma(request.form.get("huella", ""), firma)):
                    error = "Los datos cambiaron. Revisá la nueva vista previa y confirmá nuevamente."
                elif plan["diferencia"] < 0 or not plan["filas"]:
                    error = "No hay dorsales suficientes o no hay inscripciones por numerar."
                else:
                    for fila in plan["filas"]:
                        cur.execute("UPDATE inscripciones SET dorsal=%s WHERE id=%s AND evento_id=%s "
                                    "AND (dorsal IS NULL OR dorsal<=0)",
                                    (fila["propuesto"], fila["id"], evento_id))
                        if cur.rowcount != 1:
                            raise RuntimeError("La inscripción cambió durante la asignación.")
                    conn.commit()
                    resultado = [f["propuesto"] for f in plan["filas"]]
                    plan = firma = None
                    session.pop("dorsales_preview", None)
            if plan is not None:
                session["dorsales_preview"] = {"evento": evento_id, "firma": firma}
            if resultado is None:
                conn.rollback()
        else:
            conn.rollback()
    except ValueError as exc:
        conn.rollback()
        error = str(exc)
    except Exception as exc:
        conn.rollback()
        from werkzeug.exceptions import HTTPException
        if isinstance(exc, HTTPException):
            raise
        logging.exception("Error en asignación masiva de dorsales")
        error = "No se pudieron procesar los dorsales. No se guardaron cambios."
        plan = firma = None
    finally:
        cur.close()
        conn.close()
    contenido = render_template("organizador/dorsales_masivos.html", evento_id=evento_id, evento=evento,
                                distancias=distancias, valores=valores, plan=plan, huella=firma,
                                csrf=session["dorsales_csrf"], error=error, resultado=resultado)
    pagina = layout(contenido, menu=False, evento_id=evento_id)
    return pagina.replace("<html>", '<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"></head>', 1)
