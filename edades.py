"""Criterios de edad por evento. Las edades históricas nunca se actualizan aquí."""
from datetime import date, datetime

INSCRIPCION = "inscripcion"
ANIO = "anio_calendario"
CARRERA = "dia_carrera"
CRITERIOS = {
    INSCRIPCION: "Edad al inscribirse",
    ANIO: "Año calendario",
    CARRERA: "Edad cumplida el día de la carrera",
}


def fecha(valor):
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    return date.fromisoformat(str(valor)[:10]) if valor else None


def calcular_edad(nacimiento, criterio=INSCRIPCION, fecha_inscripcion=None,
                  fecha_evento=None, edad_registrada=None, hoy=None):
    criterio = criterio or INSCRIPCION
    if criterio not in CRITERIOS:
        raise ValueError("Criterio de edad inválido")
    if criterio == INSCRIPCION and edad_registrada is not None:
        return edad_registrada
    nacimiento = fecha(nacimiento)
    referencia = (fecha(fecha_inscripcion) or hoy or date.today()) if criterio == INSCRIPCION else fecha(fecha_evento)
    if not nacimiento or not referencia:
        return None
    if criterio == ANIO:
        return referencia.year - nacimiento.year
    # El 29 de febrero cumple el 1 de marzo en años no bisiestos.
    return referencia.year - nacimiento.year - (
        (referencia.month, referencia.day) < (nacimiento.month, nacimiento.day)
    )


def dentro_de_limites(edad, minimo=None, maximo=None):
    return edad is not None and (minimo is None or edad >= int(minimo)) and (
        maximo is None or edad <= int(maximo)
    )


def validar_edades_participantes(nacimientos, criterio, fecha_evento, minimo=None, maximo=None, hoy=None):
    """Devuelve el orden del primer participante fuera de los límites inclusivos."""
    for orden, nacimiento in enumerate(nacimientos, 1):
        edad = calcular_edad(nacimiento, criterio, fecha_evento=fecha_evento, hoy=hoy)
        if not dentro_de_limites(edad, minimo, maximo):
            return orden
    return None


def criterio_formulario(valor):
    if valor not in CRITERIOS:
        raise ValueError("Seleccioná un criterio de edad válido.")
    return valor


def columna_disponible(cursor):
    cursor.execute("""SELECT COUNT(*) FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='eventos' AND COLUMN_NAME='criterio_edad'""")
    fila = cursor.fetchone()
    return bool(next(iter(fila.values())) if isinstance(fila, dict) else fila[0])


def selector_criterio(actual=INSCRIPCION, disponible=True):
    opciones = "".join(
        f'<option value="{k}" {"selected" if k == actual else ""}>{v}</option>'
        for k, v in CRITERIOS.items()
    )
    aviso = "" if disponible else "<p>Aplicá la migración de criterio de edad para habilitar otros criterios.</p>"
    return f'<label>Criterio de edad<br><select name="criterio_edad" {"disabled" if not disponible else ""}>{opciones}</select></label>{aviso}<br><br>'


def advertencia_cambio(cursor, evento_id, evento, nueva_fecha, criterio):
    cambia = str(evento["fecha"]) != str(nueva_fecha) or (evento.get("criterio_edad") or INSCRIPCION) != criterio
    if not cambia:
        return False
    cursor.execute("SELECT COUNT(*) AS total FROM inscripciones WHERE evento_id=%s", (evento_id,))
    fila = cursor.fetchone()
    return bool(fila["total"] if isinstance(fila, dict) else fila[0])


AVISO_CAMBIO = ("Cambiar la fecha o el criterio puede producir diferencias de edad. "
                "Las inscripciones y categorías existentes se conservan.")
CONFIRMAR_CAMBIO = ('<label><input type="checkbox" name="confirmar_edad" value="1"> '
                    'Confirmo el cambio de fecha o criterio con inscripciones existentes.</label>')


def datos_edad_evento(cursor, evento_id):
    cursor.execute("SELECT * FROM eventos WHERE id=%s", (evento_id,))
    evento = cursor.fetchone()
    if not evento:
        return {}
    return {"criterio": evento.get("criterio_edad") or INSCRIPCION, "fecha_evento": evento["fecha"]}


def edad_inscripcion(nacimiento, evento, inscripcion, principal=True):
    # edad_evento conserva siempre la edad al inscribirse, incluso si el criterio cambió.
    return calcular_edad(nacimiento, **evento, fecha_inscripcion=inscripcion.get("fecha_inscripcion"),
                         edad_registrada=inscripcion.get("edad_evento") if principal else None)
