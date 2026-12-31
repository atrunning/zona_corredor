"""Validación de categorías individuales por distancia."""

SEXOS = ("X", "F", "M")


def entero(valor):
    if isinstance(valor, bool) or not isinstance(valor, (str, int)) or not str(valor).strip().isdigit():
        raise ValueError("Los límites y el intervalo deben ser números enteros.")
    return int(valor)


def validar_categoria(nombre, sexo, minimo=None, maximo=None):
    nombre = (nombre or "").strip()
    sexo = (sexo or "").strip().upper()
    if not nombre or len(nombre) > 50 or sexo not in SEXOS:
        raise ValueError("Ingresá un nombre de hasta 50 caracteres y un sexo válido.")
    try:
        minimo = int(minimo) if minimo not in (None, "") else None
        maximo = int(maximo) if maximo not in (None, "") else None
    except (ValueError, TypeError):
        raise ValueError("Las edades deben ser números enteros.") from None
    if (minimo is not None and not 0 <= minimo <= 150 or
        maximo is not None and not 0 <= maximo <= 150 or
        minimo is not None and maximo is not None and minimo > maximo):
        raise ValueError("El rango de edades no es válido.")
    return dict(nombre=nombre, sexo=sexo, edad_min=minimo, edad_max=maximo)


def se_superponen(a, b):
    if a["sexo"] != "X" and b["sexo"] != "X" and a["sexo"] != b["sexo"]:
        return False
    a_min, b_min = a["edad_min"], b["edad_min"]
    a_max, b_max = a["edad_max"], b["edad_max"]
    return (a_max is None or b_min is None or b_min <= a_max) and (
        b_max is None or a_min is None or a_min <= b_max)


def generar_rangos(inicio, fin, paso, sexo):
    try:
        inicio, fin, paso = entero(inicio), entero(fin), entero(paso)
    except (TypeError, ValueError):
        raise ValueError("Ingresá límites y paso válidos.") from None
    if paso <= 0 or not 0 <= inicio <= fin <= 150:
        raise ValueError("Usá edades entre 0 y 150 y un intervalo entero positivo.")
    return [validar_categoria(f"{n}-{min(n+paso-1, fin)}", sexo, n, min(n+paso-1, fin))
            for n in range(inicio, fin+1, paso)]


def generar_bloques(bloques):
    if not isinstance(bloques, list) or not 1 <= len(bloques) <= 151:
        raise ValueError("Agregá al menos un bloque válido.")
    categorias = []
    for bloque in bloques:
        if not isinstance(bloque, dict):
            raise ValueError("Bloque inválido.")
        sexos = bloque.get("sexos", [])
        if sexos not in (["X"], ["F"], ["M"], ["F", "M"]):
            raise ValueError("Seleccioná un sexo válido.")
        prefijo = (bloque.get("nombre") or "").strip()
        orden_sexos = ["M", "F"] if sexos == ["F", "M"] else sexos
        rangos = generar_rangos(bloque.get("inicio"), bloque.get("fin"), bloque.get("paso"), "X")
        for rango in rangos:
            for sexo in orden_sexos:
                cat = validar_categoria(rango["nombre"], sexo, rango["edad_min"], rango["edad_max"])
                if prefijo:
                    sufijo = f" {sexo}" if len(sexos) == 2 else ""
                    cat = validar_categoria(f"{prefijo} {cat['nombre']}{sufijo}", sexo,
                                            cat["edad_min"], cat["edad_max"])
                elif len(sexos) == 2:
                    cat["nombre"] = f"{sexo}{cat['edad_min']}A{cat['edad_max']}"
                categorias.append(cat)
    validar_lote([], categorias)
    return categorias


def validar_lote(existentes, nuevas):
    revisadas = list(existentes)
    for nueva in nuevas:
        for anterior in revisadas:
            if se_superponen(nueva, anterior):
                raise ValueError(f"Se superponen «{nueva['nombre']}» y «{anterior['nombre']}».")
        revisadas.append(nueva)
