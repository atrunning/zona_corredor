import hmac
import json
import logging
import secrets

from flask import Blueprint, abort, redirect, render_template, request, session, url_for
from categorias_evento import generar_bloques, generar_rangos, validar_categoria, validar_lote
from db import get_db_connection
from edades import CRITERIOS, INSCRIPCION
from layout import layout

bp = Blueprint("categorias", __name__)


def ids_validos(valores):
    try:
        ids = sorted({int(v) for v in valores})
    except (TypeError, ValueError):
        raise ValueError("Seleccioná distancias válidas.") from None
    if not ids or min(ids) <= 0:
        raise ValueError("Seleccioná al menos una distancia.")
    return ids


def evento_propio(q, evento, org, bloquear=False):
    q.execute("SELECT * FROM eventos WHERE id=%s AND organizador_id=%s" +
              (" FOR UPDATE" if bloquear else ""), (evento, org))
    fila = q.fetchone()
    if not fila:
        abort(403)
    return fila


def categorias_distancia(q, distancia):
    q.execute("SELECT id, nombre, sexo, edad_min, edad_max FROM categorias WHERE distancia_id=%s ORDER BY edad_min, nombre, id", (distancia,))
    return q.fetchall()


def como_categoria(fila):
    return validar_categoria(fila["nombre"], fila["sexo"] or "X", fila["edad_min"], fila["edad_max"])


def leer_bloques():
    try:
        bloques = json.loads(request.form.get("bloques", ""))
    except (ValueError, TypeError):
        raise ValueError("Los bloques enviados no son válidos.") from None
    return bloques, generar_bloques(bloques)


@bp.route("/evento/<int:evento_id>/categorias", methods=["GET", "POST"])
def configurar(evento_id):
    org = session.get("organizador_id")
    if not org:
        abort(403)
    if "categorias_csrf" not in session:
        session["categorias_csrf"] = secrets.token_urlsafe(32)
    if request.method == "POST" and not hmac.compare_digest(
            request.form.get("csrf", "").encode(), session["categorias_csrf"].encode()):
        abort(403)
    conn = get_db_connection()
    q = conn.cursor(dictionary=True)
    error = None
    preview = None
    bloques = []
    destinos_preview = []
    try:
        evento = evento_propio(q, evento_id, org, request.method == "POST")
        if request.method == "POST":
            accion = request.form.get("accion")
            q.execute("SELECT id FROM distancias WHERE evento_id=%s", (evento_id,))
            permitidas = {r["id"] for r in q.fetchall()}
            if accion in ("editar", "eliminar"):
                try:
                    categoria_id = int(request.form.get("categoria_id", ""))
                except ValueError:
                    raise ValueError("Categoría inválida.") from None
                q.execute("""SELECT c.* FROM categorias c JOIN distancias d ON d.id=c.distancia_id
                             WHERE c.id=%s AND d.evento_id=%s FOR UPDATE""", (categoria_id, evento_id))
                actual = q.fetchone()
                if not actual:
                    abort(403)
                distancia = actual["distancia_id"]
                if accion == "eliminar":
                    q.execute("SELECT id FROM inscripciones WHERE categoria_id=%s LIMIT 1 FOR UPDATE", (categoria_id,))
                    if q.fetchone():
                        raise ValueError("No se puede eliminar una categoría con inscripciones asociadas.")
                    q.execute("DELETE FROM categorias WHERE id=%s", (categoria_id,))
                else:
                    nueva = validar_categoria(request.form.get("nombre"), request.form.get("sexo"),
                                              request.form.get("minimo"), request.form.get("maximo"))
                    validar_lote([como_categoria(c) for c in categorias_distancia(q, distancia)
                                  if c["id"] != categoria_id], [nueva])
                    q.execute("UPDATE categorias SET nombre=%s, sexo=%s, edad_min=%s, edad_max=%s WHERE id=%s",
                              (nueva["nombre"], nueva["sexo"], nueva["edad_min"], nueva["edad_max"], categoria_id))
            elif accion in ("crear", "rangos", "copiar", "previsualizar_bloques", "confirmar_bloques"):
                destinos = ids_validos(request.form.getlist("distancias"))
                if not set(destinos) <= permitidas:
                    abort(403)
                if accion == "crear":
                    nuevas = [validar_categoria(request.form.get("nombre"), request.form.get("sexo"),
                                                 request.form.get("minimo"), request.form.get("maximo"))]
                elif accion in ("previsualizar_bloques", "confirmar_bloques"):
                    bloques, nuevas = leer_bloques()
                    if accion == "confirmar_bloques":
                        nombres = request.form.getlist("nombre_categoria")
                        if len(nombres) != len(nuevas):
                            raise ValueError("La vista previa cambió. Generala nuevamente.")
                        nuevas = [validar_categoria(nombre, cat["sexo"], cat["edad_min"], cat["edad_max"])
                                  for nombre, cat in zip(nombres, nuevas)]
                elif accion == "rangos":
                    nuevas = generar_rangos(request.form.get("minimo"), request.form.get("maximo"),
                                            request.form.get("paso"), request.form.get("sexo"))
                else:
                    try:
                        origen = int(request.form.get("origen", ""))
                    except ValueError:
                        raise ValueError("Seleccioná una distancia de origen.") from None
                    q.execute("""SELECT d.id, e.organizador_id FROM distancias d
                                 JOIN eventos e ON e.id=d.evento_id WHERE d.id=%s""", (origen,))
                    fuente = q.fetchone()
                    if not fuente or fuente["organizador_id"] != org:
                        abort(403)
                    if origen in destinos:
                        raise ValueError("El origen no puede ser un destino.")
                    nuevas = [como_categoria(c) for c in categorias_distancia(q, origen)]
                    if not nuevas:
                        raise ValueError("La distancia de origen no tiene categorías.")
                for distancia in destinos:
                    validar_lote([como_categoria(c) for c in categorias_distancia(q, distancia)], nuevas)
                if accion == "previsualizar_bloques":
                    preview = nuevas
                    destinos_preview = destinos
                else:
                    for distancia in destinos:
                        for nueva in nuevas:
                            q.execute("INSERT INTO categorias (distancia_id,nombre,sexo,edad_min,edad_max) VALUES (%s,%s,%s,%s,%s)",
                                      (distancia, nueva["nombre"], nueva["sexo"], nueva["edad_min"], nueva["edad_max"]))
            else:
                raise ValueError("Acción inválida.")
            if preview is None:
                conn.commit()
                return redirect(url_for("categorias.configurar", evento_id=evento_id, guardado=1))
            conn.rollback()
        q.execute("SELECT id,nombre FROM distancias WHERE evento_id=%s ORDER BY nombre,id", (evento_id,))
        distancias = q.fetchall()
        for d in distancias:
            d["categorias"] = categorias_distancia(q, d["id"])
        q.execute("""SELECT d.id,d.nombre,e.nombre AS evento FROM distancias d JOIN eventos e ON e.id=d.evento_id
                     WHERE e.organizador_id=%s ORDER BY e.nombre,d.nombre,d.id""", (org,))
        fuentes = q.fetchall()
    except ValueError as exc:
        conn.rollback()
        error = str(exc)
        q.execute("SELECT id,nombre FROM distancias WHERE evento_id=%s ORDER BY nombre,id", (evento_id,))
        distancias = q.fetchall()
        for d in distancias:
            d["categorias"] = categorias_distancia(q, d["id"])
        q.execute("""SELECT d.id,d.nombre,e.nombre AS evento FROM distancias d JOIN eventos e ON e.id=d.evento_id
                     WHERE e.organizador_id=%s ORDER BY e.nombre,d.nombre,d.id""", (org,))
        fuentes = q.fetchall()
    except Exception:
        conn.rollback()
        raise
    finally:
        q.close()
        conn.close()
    contenido = render_template("organizador/categorias.html", evento=evento, distancias=distancias,
                                fuentes=fuentes, criterio=CRITERIOS.get(evento.get("criterio_edad") or INSCRIPCION),
                                preview=preview, bloques=bloques, destinos_preview=destinos_preview,
                                bloques_json=json.dumps(bloques, ensure_ascii=False),
                                csrf=session["categorias_csrf"], error=error, guardado=request.args.get("guardado"))
    return layout(contenido, evento_id=evento_id)
