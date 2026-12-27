"""Asignación de un dorsal por inscripción (también en equipos)."""
import hashlib
import json

ESTADOS = ("pagado", "gratis", "bonificado", "pendiente")
ORDENES = ("nombre", "inscripcion", "pago", "sexo_categoria")


def validar_filtros(datos):
    try:
        inicial, final = int(datos["inicial"]), int(datos["final"])
        distancia = int(datos.get("distancia") or 0)
    except (ValueError, TypeError, KeyError):
        raise ValueError("Ingresá un rango y una distancia válidos.") from None
    if not 1 <= inicial <= final <= 2147483647 or distancia < 0:
        raise ValueError("El rango debe ser positivo y el final mayor o igual al inicial.")
    orden = datos.get("orden")
    estados = sorted(set(datos.get("estados", [])))
    if orden not in ORDENES or not estados or not set(estados) <= set(ESTADOS):
        raise ValueError("Seleccioná un orden y al menos un estado.")
    return dict(inicial=inicial, final=final, distancia=distancia, orden=orden, estados=estados)


def cargar_datos(cursor, evento_id, bloquear=False):
    # Las lecturas con bloqueo ven el estado actual de InnoDB.
    bloqueo = " FOR UPDATE" if bloquear else ""
    cursor.execute("SELECT id, dorsal, numero_inscripcion, distancia_id, persona_id, "
                   "estado, estado_pago, fecha_inscripcion, categoria_id "
                   "FROM inscripciones WHERE evento_id=%s ORDER BY id" + bloqueo, (evento_id,))
    inscripciones = cursor.fetchall()
    cursor.execute("""
        SELECT p.nombre, p.apellido, p.genero, d.nombre AS distancia,
               c.nombre AS categoria, i.id AS inscripcion_id
        FROM inscripciones i
        JOIN personas p ON p.id=i.persona_id
        JOIN distancias d ON d.id=i.distancia_id
        LEFT JOIN categorias c ON c.id=i.categoria_id
        WHERE i.evento_id=%s
    """, (evento_id,))
    personas = {r["inscripcion_id"]: r for r in cursor.fetchall()}
    cursor.execute("""
        SELECT p.id, p.inscripcion_id, p.estado, p.fecha_confirmacion
        FROM pagos p JOIN inscripciones i ON i.id=p.inscripcion_id
        WHERE i.evento_id=%s ORDER BY p.id
    """ + bloqueo, (evento_id,))
    pagos = {}
    for p in cursor.fetchall():
        if p["estado"] in ("aprobado", "pagado"):
            anterior = pagos.get(p["inscripcion_id"])
            fecha = p["fecha_confirmacion"]
            if anterior is None or (fecha and (not anterior or fecha > anterior)):
                pagos[p["inscripcion_id"]] = fecha
    return inscripciones, personas, pagos


def preparar_plan(datos, filtros):
    inscripciones, personas, pagos = datos
    usados = {int(i["dorsal"]) for i in inscripciones if i["dorsal"] and int(i["dorsal"]) > 0}
    inicio, fin = filtros["inicial"], filtros["final"]
    ocupados = {n for n in usados if inicio <= n <= fin}
    seleccion = []
    for i in inscripciones:
        if i["estado"] == "cancelada":
            continue
        if filtros["distancia"] and i["distancia_id"] != filtros["distancia"]:
            continue
        estado = "pagado" if i["id"] in pagos else i["estado_pago"]
        if estado == "aprobado":
            estado = "pagado"
        if estado not in filtros["estados"]:
            continue
        p = personas.get(i["id"])
        if not p:
            continue
        seleccion.append(dict(i, **p, pago=estado, fecha_pago=pagos.get(i["id"])))
    def clave(r):
        nombre = ((r["apellido"] or "").casefold(), (r["nombre"] or "").casefold())
        if filtros["orden"] == "inscripcion":
            return (str(r["fecha_inscripcion"] or "9999"), r["id"])
        if filtros["orden"] == "pago":
            return (r["fecha_pago"] is None, str(r["fecha_pago"] or ""), r["id"])
        if filtros["orden"] == "sexo_categoria":
            return ((r["genero"] or "").casefold(), (r["categoria"] or "").casefold(), *nombre, r["id"])
        return (*nombre, r["id"])
    seleccion.sort(key=clave)
    pendientes = [r for r in seleccion if not r["dorsal"] or r["dorsal"] <= 0]
    disponibles = fin - inicio + 1 - len(ocupados)
    diferencia = disponibles - len(pendientes)
    filas = []
    if diferencia < 0:
        filas = [dict(r, propuesto=None) for r in pendientes]
    else:
        numero = inicio
        for r in pendientes:
            while numero in ocupados:
                numero += 1
            filas.append(dict(r, propuesto=numero))
            numero += 1
    return dict(total=len(seleccion), ya_numerados=len(seleccion)-len(pendientes),
                pendientes=len(pendientes), ocupados=len(ocupados), disponibles=disponibles,
                diferencia=diferencia, filas=filas)


def huella(plan, filtros, datos):
    contenido = json.dumps([filtros, plan, datos], sort_keys=True, default=str, ensure_ascii=True)
    return hashlib.sha256(contenido.encode()).hexdigest()
