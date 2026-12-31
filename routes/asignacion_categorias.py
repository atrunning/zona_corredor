import hmac
import logging
import secrets

from flask import Blueprint, abort, render_template, request, session
from asignacion_categorias import ESTADOS, crear_plan, huella
from db import get_db_connection
from edades import CRITERIOS, INSCRIPCION
from layout import layout

bp = Blueprint("asignacion_categorias", __name__)


def cargar(q, evento, bloquear=False):
    q.execute("SELECT id,nombre,fecha,criterio_edad FROM eventos WHERE id=%s", (evento,))
    e = q.fetchone()
    edad = dict(criterio=e["criterio_edad"] or INSCRIPCION, fecha_evento=e["fecha"])
    q.execute("SELECT id,nombre,participantes_por_inscripcion,es_posta FROM distancias WHERE evento_id=%s ORDER BY id", (evento,))
    distancias = q.fetchall()
    q.execute("""SELECT c.id,c.distancia_id,c.nombre,c.sexo,c.edad_min,c.edad_max
                 FROM categorias c JOIN distancias d ON d.id=c.distancia_id
                 WHERE d.evento_id=%s ORDER BY c.id""" + (" FOR UPDATE" if bloquear else ""), (evento,))
    categorias = q.fetchall()
    q.execute("""SELECT i.id,i.dorsal,i.distancia_id,i.categoria_id,i.estado,i.estado_pago,
                 i.fecha_inscripcion,i.edad_evento,p.nombre,p.apellido,p.genero,p.fecha_nac,
                 d.nombre AS distancia,d.participantes_por_inscripcion AS participantes,d.es_posta,
                 EXISTS(SELECT 1 FROM inscripcion_participantes ip WHERE ip.inscripcion_id=i.id AND ip.orden>=2) AS tiene_segundo,
                 EXISTS(SELECT 1 FROM pagos pa WHERE pa.inscripcion_id=i.id AND pa.estado IN ('aprobado','pagado')) AS pago_aprobado
                 FROM inscripciones i JOIN personas p ON p.id=i.persona_id
                 JOIN distancias d ON d.id=i.distancia_id WHERE i.evento_id=%s ORDER BY i.id""" +
              (" FOR UPDATE" if bloquear else ""), (evento,))
    return edad, distancias, categorias, q.fetchall()


@bp.route("/evento/<int:evento_id>/categorias/masiva", methods=["GET", "POST"])
def asignar(evento_id):
    org = session.get("organizador_id")
    if not org:
        abort(403)
    if "categorias_masiva_csrf" not in session:
        session["categorias_masiva_csrf"] = secrets.token_urlsafe(32)
    if request.method == "POST" and not hmac.compare_digest(
            request.form.get("csrf", "").encode(), session["categorias_masiva_csrf"].encode()):
        abort(403)
    conn = get_db_connection()
    q = conn.cursor(dictionary=True)
    plan = error = resultado = firma = None
    filtros = dict(distancias=[], estados=["pagado", "gratis", "bonificado"], recalcular=False)
    try:
        conn.start_transaction(isolation_level="READ COMMITTED")
        confirmar = request.method == "POST" and request.form.get("accion") == "confirmar"
        q.execute("SELECT id FROM eventos WHERE id=%s AND organizador_id=%s" +
                  (" FOR UPDATE" if confirmar else ""), (evento_id, org))
        if not q.fetchone():
            abort(403)
        edad, distancias, cats, ins = cargar(q, evento_id, confirmar)
        q.execute("SELECT nombre FROM eventos WHERE id=%s", (evento_id,))
        nombre_evento = q.fetchone()["nombre"]
        if request.method == "POST":
            try:
                ids = sorted({int(v) for v in request.form.getlist("distancias")})
            except ValueError:
                raise ValueError("Distancias inválidas.") from None
            estados = sorted(set(request.form.getlist("estados")))
            permitidas = {d["id"] for d in distancias
                           if d["participantes_por_inscripcion"] == 1 and not d["es_posta"]}
            if not set(ids) <= permitidas or not estados or not set(estados) <= set(ESTADOS):
                raise ValueError("Seleccioná distancias individuales y estados válidos.")
            filtros = dict(distancias=ids, estados=estados, recalcular=request.form.get("recalcular") == "1")
            plan = crear_plan(ins, cats, edad, filtros)
            firma = huella(ins, cats, edad, filtros)
            if confirmar:
                previa = session.get("categorias_masiva_preview", {})
                if (previa.get("evento") != evento_id or
                    not hmac.compare_digest(previa.get("firma", ""), firma) or
                    not hmac.compare_digest(request.form.get("huella", ""), firma)):
                    error = "Los datos cambiaron. Revisá la nueva vista previa y confirmá nuevamente."
                else:
                    cambios = [f for f in plan["filas"] if f["motivo"] in ("Nueva", "Modificada")]
                    for f in cambios:
                        q.execute("""UPDATE inscripciones SET categoria_id=%s
                                     WHERE id=%s AND evento_id=%s AND categoria_id <=> %s""",
                                  (f["propuesta"], f["id"], evento_id, f["categoria_id"]))
                        if q.rowcount != 1:
                            raise RuntimeError("La inscripción cambió durante la asignación.")
                    conn.commit()
                    resultado = len(cambios)
                    plan = firma = None
                    session.pop("categorias_masiva_preview", None)
            if plan is not None:
                session["categorias_masiva_preview"] = dict(evento=evento_id, firma=firma)
        if resultado is None:
            conn.rollback()
    except ValueError as exc:
        conn.rollback()
        error = str(exc)
        plan = firma = None
    except Exception as exc:
        conn.rollback()
        from werkzeug.exceptions import HTTPException
        if isinstance(exc, HTTPException):
            raise
        logging.exception("Error en asignación masiva de categorías")
        error = "No se guardaron cambios. Intentá nuevamente."
        plan = firma = None
    finally:
        q.close()
        conn.close()
    contenido = render_template("organizador/asignacion_categorias.html", evento_id=evento_id,
        nombre=nombre_evento, distancias=[d for d in distancias if d["participantes_por_inscripcion"] == 1 and not d["es_posta"]],
        filtros=filtros, plan=plan, firma=firma, error=error, resultado=resultado,
        csrf=session["categorias_masiva_csrf"], estados=ESTADOS,
        criterio=CRITERIOS.get(edad["criterio"], CRITERIOS[INSCRIPCION]))
    return layout(contenido, evento_id=evento_id)
