"""Planificación de categorías individuales sin escrituras."""
import hashlib
import json

from edades import dentro_de_limites, edad_inscripcion

ESTADOS = ("pagado", "gratis", "bonificado", "pendiente")


def crear_plan(inscripciones, categorias, evento_edad, filtros):
    por_distancia = {}
    nombres = {c["id"]: c["nombre"] for c in categorias}
    for cat in categorias:
        por_distancia.setdefault(cat["distancia_id"], []).append(cat)
    resumen = dict(seleccionadas=0, nuevas=0, conservadas=0, modificadas=0,
                   sin_categoria=0, ambiguas=0, equipos_excluidos=0)
    filas = []
    for i in inscripciones:
        if i["estado"] == "cancelada":
            continue
        estado = i["estado_pago"]
        if estado == "aprobado" or i["pago_aprobado"]:
            estado = "pagado"
        if estado not in filtros["estados"]:
            continue
        if i["participantes"] != 1 or i["es_posta"] or i["tiene_segundo"]:
            resumen["equipos_excluidos"] += 1
            continue
        if filtros["distancias"] and i["distancia_id"] not in filtros["distancias"]:
            continue
        resumen["seleccionadas"] += 1
        edad = edad_inscripcion(i["fecha_nac"], evento_edad, i)
        sexo = (i["genero"] or "").strip().upper()
        compatibles = [c for c in por_distancia.get(i["distancia_id"], [])
                       if (c["sexo"] or "X").upper() in ("X", sexo)
                       and dentro_de_limites(edad, c["edad_min"], c["edad_max"])]
        actual = i["categoria_id"]
        propuesta = actual
        if actual is not None and not filtros["recalcular"]:
            motivo = "Conservada"
            resumen["conservadas"] += 1
        elif len(compatibles) > 1:
            motivo = "Ambigua"
            resumen["ambiguas"] += 1
        elif not compatibles:
            motivo = "Sin coincidencia"
            resumen["sin_categoria"] += 1
        else:
            propuesta = compatibles[0]["id"]
            if propuesta == actual:
                motivo = "Conservada"
                resumen["conservadas"] += 1
            elif actual is None:
                motivo = "Nueva"
                resumen["nuevas"] += 1
            else:
                motivo = "Modificada"
                resumen["modificadas"] += 1
        filas.append(dict(i, edad=edad, propuesta=propuesta, motivo=motivo,
                          actual_nombre=nombres.get(actual, "—"),
                          propuesta_nombre=nombres.get(propuesta, "—")))
    return dict(resumen=resumen, filas=filas)


def huella(datos, categorias, evento_edad, filtros):
    raw = json.dumps([datos, categorias, evento_edad, filtros], sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()
