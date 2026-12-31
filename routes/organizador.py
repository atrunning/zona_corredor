from flask import Blueprint, request, jsonify, redirect
from edades import (CRITERIOS, INSCRIPCION, calcular_edad, columna_disponible,
                    criterio_formulario, selector_criterio, advertencia_cambio,
                    AVISO_CAMBIO, CONFIRMAR_CAMBIO, datos_edad_evento, edad_inscripcion)
from db import get_db_connection
from almacenamiento import guardar_archivo, servir_archivo, url_archivo
from cupones import CONDICION_USO_CUPON, reservar_uso_cupon
from layout import layout
import os
from werkzeug.utils import secure_filename
from PIL import Image
from flask import send_file
from openpyxl import Workbook
import io
from flask import session, redirect
from datetime import date, datetime
from stock_remeras import (
    contar_seleccionados,
    guardar_talle_participante,
    normalizar_talle,
    obtener_talles_comprometidos,
    obtener_talles_inscripcion,
    presentacion_disponibilidad,
    validar_cambio_stock_talles,
    validar_stock_talles,
)
organizador_bp = Blueprint("organizador", __name__)


@organizador_bp.route("/evento/<int:evento_id>/inscriptos")
def ver_inscriptos(evento_id):
    tab = request.args.get("tab") or "resumen"
    mostrar_vencidos = request.args.get("mostrar_vencidos") == "1"

    pagina = request.args.get("pagina", 1, type=int)
    buscar = request.args.get("buscar", "").strip()

    if pagina < 1:
        pagina = 1

    por_pagina = 100
    offset = (pagina - 1) * por_pagina

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # ---------------------------
    # Total general del evento
    # ---------------------------
    cursor.execute("""
        SELECT COUNT(*) AS total
        FROM inscripciones
        WHERE evento_id = %s
    """, (evento_id,))
    total_evento = cursor.fetchone()["total"]

    # ---------------------------
    # Totales por distancia
    # ---------------------------
    cursor.execute("""
    SELECT 
        d.id,
        d.nombre,
        d.cupo,

        COUNT(i.id) AS total,

        SUM(CASE WHEN i.estado_pago IN ('pagado','bonificado','gratis')
                  OR EXISTS (
                      SELECT 1 FROM pagos pay
                      WHERE pay.inscripcion_id = i.id
                        AND pay.estado IN ('aprobado','pagado')
                  ) THEN 1 ELSE 0 END) AS pagados,
        SUM(CASE WHEN i.estado_pago = 'pendiente' THEN 1 ELSE 0 END) AS pendientes,
        SUM(CASE WHEN i.estado_pago = 'vencido' THEN 1 ELSE 0 END) AS vencidos

    FROM distancias d

    LEFT JOIN inscripciones i
        ON d.id = i.distancia_id
        AND i.evento_id = %s

    WHERE d.evento_id = %s
    AND d.activo = 1
                   
    GROUP BY d.id
    """, (evento_id, evento_id))

    
    distancias = cursor.fetchall()

    cursor.execute("""
    SELECT COUNT(*) AS total
    FROM inscripciones
    WHERE evento_id = %s
    AND estado_pago = 'vencido'
    """, (evento_id,))

    total_vencidos = cursor.fetchone()["total"]
    
    
    # ---------------------------
    # Listado completo
    # ---------------------------

    sql = """
    SELECT
        i.id,
        i.numero_inscripcion,
        i.fecha_inscripcion,
        i.dorsal,
        p.nombre,
        p.apellido,
        p.dni,
        p.fecha_nac, p.genero, i.fecha_inscripcion, i.edad_evento,
        c.nombre AS categoria,
        d.nombre AS distancia,
        p.email,
        p.celular,
        i.estado_pago,
        EXISTS (
            SELECT 1 FROM pagos pay
            WHERE pay.inscripcion_id = i.id
              AND pay.estado IN ('aprobado','pagado')
        ) AS pago_confirmado,
        t.nombre AS team
    FROM inscripciones i
    JOIN personas p ON p.id = i.persona_id
    JOIN distancias d ON d.id = i.distancia_id
    LEFT JOIN categorias c ON c.id = i.categoria_id
    LEFT JOIN teams t ON p.team_id = t.id
    WHERE i.evento_id = %s
    """

    if not mostrar_vencidos:
        sql += " AND (i.estado_pago <> 'vencido' OR EXISTS (SELECT 1 FROM pagos pay WHERE pay.inscripcion_id = i.id AND pay.estado IN ('aprobado','pagado'))) "

    parametros = [evento_id]

    if buscar:

        sql += """
        AND (
            LOWER(p.nombre) LIKE %s
            OR LOWER(p.apellido) LIKE %s
            OR LOWER(CONCAT(p.nombre, ' ', p.apellido)) LIKE %s
            OR p.dni LIKE %s
            OR LOWER(p.email) LIKE %s
            OR CAST(i.numero_inscripcion AS CHAR) LIKE %s
        )
        """

        filtro = f"%{buscar.lower()}%"

        parametros.extend([
            filtro,
            filtro,
            filtro,
            filtro,
            filtro,
            filtro
        ])    

    # ---------------------------
    # Total de inscriptos a mostrar
    # ---------------------------

    sql_total = """
    SELECT COUNT(*) AS total
    FROM inscripciones i
    JOIN personas p ON p.id = i.persona_id
    WHERE i.evento_id = %s
    """

    parametros_total = [evento_id]

    if not mostrar_vencidos:
        sql_total += " AND (i.estado_pago <> 'vencido' OR EXISTS (SELECT 1 FROM pagos pay WHERE pay.inscripcion_id = i.id AND pay.estado IN ('aprobado','pagado'))) "

    if buscar:

        sql_total += """
        AND (
            LOWER(p.nombre) LIKE %s
            OR LOWER(p.apellido) LIKE %s
            OR LOWER(CONCAT(p.nombre, ' ', p.apellido)) LIKE %s
            OR p.dni LIKE %s
            OR LOWER(p.email) LIKE %s
            OR CAST(i.numero_inscripcion AS CHAR) LIKE %s
        )
        """

        filtro = f"%{buscar.lower()}%"

        parametros_total.extend([
            filtro,
            filtro,
            filtro,
            filtro,
            filtro,
            filtro
        ])

    cursor.execute(sql_total, parametros_total)

    total_inscriptos = cursor.fetchone()["total"]

    total_paginas = max(
        1,
        (total_inscriptos + por_pagina - 1) // por_pagina
    )

    # Por seguridad
    if pagina > total_paginas:
        pagina = total_paginas
        offset = (pagina - 1) * por_pagina


    # ---------------------------
    # Listado paginado
    # ---------------------------

    sql += """
    ORDER BY i.fecha_inscripcion DESC
    LIMIT %s OFFSET %s
    """

    parametros.extend([
    por_pagina,
    offset
    ])

    cursor.execute(
        sql,
        parametros
    )

    inscriptos = cursor.fetchall()
    evento_edad = datos_edad_evento(cursor, evento_id)
    # ---------------------------
    # Campos extra del evento
    # ---------------------------

    cursor.execute("""
    SELECT
        dc.id,
        dc.nombre
    FROM distancia_campos dc
    JOIN distancias d
        ON d.id = dc.distancia_id
    WHERE d.evento_id = %s
    ORDER BY dc.id
    """, (evento_id,))

    campos_extra = cursor.fetchall()
        

    salida = f"""
    <a href="/evento/{evento_id}/panel" style="
    display:inline-block;
    margin-bottom:15px;
    padding:8px 15px;
    background:#1976d2;
    color:white;
    border-radius:6px;
    text-decoration:none;
    ">
    ← Volver al panel
    </a>

    <h1>Inscriptos del evento</h1>
    <a href="/evento/{evento_id}/dorsales/masiva"
       style="display:inline-block;background:#1976d2;color:white;padding:10px 16px;border-radius:6px;text-decoration:none;margin-bottom:12px">Asignación masiva de dorsales</a>
    """

    # -------------------
    # RESUMEN
    # -------------------

    salida += f"""
    

    <input type="hidden" name="tab" id="tab_actual" value="{tab}">

    <div id="resumen" style="display:none">
    """
    
    salida += "<div style='display:flex;gap:20px;flex-wrap:wrap;margin-bottom:30px'>"

    for d in distancias:

        salida += f"""
        <div style='
        background:#f5f5f5;
        padding:15px;
        border-radius:10px;
        width:220px;
        border-left:6px solid #1976d2;
        '>
        <b>{d['nombre']}</b><br><br>

        Total: {"{:,.0f}".format(d['total']).replace(",", ".")}<br>
        <span style='color:green'>Pagados: {d['pagados']}</span><br>
        <span style='color:orange'>Pendientes: {d['pendientes']}</span><br>
        <span style='color:red'>Vencidos: {d['vencidos']}</span>

        </div>
        """

    salida += "</div>"

    salida += f"""
    <div style="margin-bottom:15px">

        <label>
            <input type="checkbox"
            {"checked" if mostrar_vencidos else ""}
            onchange="window.location='?mostrar_vencidos='+(this.checked?1:0)">
            Mostrar vencidos ({total_vencidos})
        </label>

        <br><br>

        <div style="display:flex; align-items:center; gap:15px;">

            <input type="text"
                id="buscar"
                value="{buscar}"
                placeholder="Buscar por nombre, DNI o email..."
                style="
                    padding:8px;
                    width:380px;
                    border:1px solid #ccc;
                    border-radius:6px;
                    height:38px;
                    box-sizing:border-box;
                ">

            <input type="text"
                id="buscar_referencia"
                placeholder="Referencia MP"
                onkeyup="buscarReferencia()"
                style="
                    padding:8px;
                    width:220px;
                    border:1px solid #ccc;
                    border-radius:6px;
                    height:38px;
                    box-sizing:border-box;
                ">

        </div>

    </div>
    """
    salida += f"""
    <script>

    function buscarReferencia() {{

        let referencia = document.getElementById("buscar_referencia").value.trim();

        if (referencia == "") {{
            document.getElementById("buscar").value = "";
            document.getElementById("buscar").dispatchEvent(new KeyboardEvent("keyup"));
            return;
        }}

        fetch("/evento/{evento_id}/buscar_referencia?referencia=" + encodeURIComponent(referencia))
        .then(response => response.json())
        .then(data => {{

            if (data.ok) {{

                let buscar = document.getElementById("buscar");
                buscar.value = data.numero_inscripcion.toLowerCase();

                let filas = document.querySelectorAll("#tabla_inscriptos tr");

                filas.forEach(function(fila, index){{

                    if(index === 0) return;

                    let texto = fila.innerText.toLowerCase();

                    fila.style.display = texto.includes(buscar.value) ? "" : "none";

                }});

            }} else {{

                alert("No se encontró esa referencia.");

            }}
        }});

    }}

    </script>
    """

    # -----------------------
    # TABLA INSCRIPTOS
    # -----------------------
    salida += f"""
        <div style="display:flex;justify-content:space-between;align-items:center;margin:20px 0;">

            <h2>Listado de inscriptos</h2>

            <a href="/evento/{evento_id}/inscripcion_manual">
                <button style="
                    background:#2e7d32;
                    color:white;
                    border:none;
                    padding:12px 18px;
                    border-radius:8px;
                    font-weight:bold;
                    cursor:pointer;
                ">
                    ➕ Inscripción nueva
                </button>
            </a>

        </div>
        """

    
    salida += """
    <div style="
    max-height:60vh;
    overflow-y:auto;
    border:1px solid #ccc;
    border-radius:6px
    ">

    <table id="tabla_inscriptos"
    style="
    border-collapse:collapse;
    width:100%;
    font-size:13px
    " border="1" cellpadding="6">
    """

    salida += """
    <tr style="background:#eee">
    <th>Código</th>
    <th>Fecha</th>
    <th>Nombre</th>
    <th>Email</th>
    <th>Documento</th>
    <th>Edad</th>
    <th>Competición</th>
    <th>Categoría</th>
    <th>Team</th>
    <th>Número</th>
    <th>Estado</th>
    """

    for campo in campos_extra:
        salida += f"<th>{campo['nombre']}</th>"

    salida += """

    <th>Editar</th>
        </tr>
        """
        

    for ins in inscriptos:
        
        # 🔥 LIMPIAR TEAM PRIMERO
        team = ins.get("team")

        if team:
            team = team.strip()
            if team.lower() == "none" or team == "":
                team = "Sin equipo"
        else:
            team = "Sin equipo"

        # resto de lógica
        edad = "-"

        if ins["fecha_nac"]:
            edad = edad_inscripcion(ins["fecha_nac"], evento_edad, ins)

        estado_db = ins["estado_pago"]

        if estado_db == "pagado":
            estado = "<span style='background:#4caf50;color:white;padding:4px 8px;border-radius:4px'>Pagado</span>"
        elif estado_db == "pendiente":
            estado = "<span style='background:#ff9800;color:white;padding:4px 8px;border-radius:4px'>Pendiente</span>"
        elif estado_db == "bonificado":
             estado = "<span style='background:#2196F3;color:white;padding:4px 8px;border-radius:4px'>🎁 Bonificado</span>"    
        elif estado_db == "vencido" and ins.get("pago_confirmado"):
            estado = "<span style='background:#fff3cd;color:#664d03;padding:4px 8px;border-radius:4px'>Pago aprobado - revisar</span>"
        elif estado_db == "vencido":
            estado = "<span style='background:#f44336;color:white;padding:4px 8px;border-radius:4px'>Vencido</span>"
        else:
            estado = estado_db

        fecha = ins["fecha_inscripcion"].strftime("%d/%m/%Y %H:%M")

        # ---------------------------
        # Respuestas campos extra
        # ---------------------------

        cursor.execute("""
        SELECT campo_id, valor
        FROM inscripcion_respuestas
        WHERE inscripcion_id = %s
        """, (ins["id"],))

        respuestas_db = cursor.fetchall()

        respuestas = {}

        for r in respuestas_db:
            respuestas[r["campo_id"]] = r["valor"]

        # 👇 RECIÉN ACÁ LO USÁS
        
        salida += f"""
        <tr id="fila_{ins['numero_inscripcion']}">
        <td>{ins['numero_inscripcion']}</td>
        <td>{fecha}</td>
        <td>{ins['nombre']} {ins['apellido']}</td>
        <td>{ins['email']}</td>
        <td>{ins['dni']}</td>
        <td>{edad}</td>
        <td>{ins['distancia']}</td>
        <td>{ins['categoria'] or '-'}</td>
        <td>{team}</td>
        <td>{ins['dorsal'] if ins['dorsal'] else '-'}</td>
        <td>{estado}</td>
        """

        for campo in campos_extra:

            valor = respuestas.get(campo["id"], "-")

            salida += f"<td>{valor}</td>"

        salida += f"""
        <td>

        <a href="/inscripcion/{ins['numero_inscripcion']}">
        <button type="button">✏️</button>
        </a>

        <a href="/inscripcion/{ins['numero_inscripcion']}/eliminar"
        onclick="return confirm('¿Eliminar esta inscripción?');">
        <button type="button">🗑️</button>
        </a>

        </td>

        </tr>
        """

    salida += "</table></div>"
    inicio = offset + 1
    fin = min(offset + por_pagina, total_inscriptos)

    url_base = f"/evento/{evento_id}/inscriptos"

    salida += f"""
    <div style="
        display:flex;
        justify-content:center;
        align-items:center;
        gap:10px;
        margin:20px 0;
        flex-wrap:wrap;
    ">

    """

    # Primera
    if pagina > 1:
        salida += f'''
        <a href="{url_base}?pagina=1&mostrar_vencidos={1 if mostrar_vencidos else 0}">
            <button>« Primera</button>
        </a>

        <a href="{url_base}?pagina={pagina - 1}&mostrar_vencidos={1 if mostrar_vencidos else 0}">
            <button>‹ Anterior</button>
        </a>
        '''

    salida += f"""
    <span style="font-weight:bold">
        Mostrando {inicio} a {fin} de {total_inscriptos}
        | Página {pagina} de {total_paginas}
    </span>
    """

    # Siguiente
    if pagina < total_paginas:
        salida += f'''
        <a href="{url_base}?pagina={pagina + 1}&mostrar_vencidos={1 if mostrar_vencidos else 0}">
            <button>Siguiente ›</button>
        </a>

        <a href="{url_base}?pagina={total_paginas}&mostrar_vencidos={1 if mostrar_vencidos else 0}">
            <button>Última »</button>
        </a>
        '''

    salida += "</div>"

    

    salida += """
    <script>

    let temporizadorBusqueda;
    const claveEstadoBusqueda = "organizador_busqueda_activa";

    // Al aplicar el filtro se recarga la página. Recuperamos el foco y el cursor
    // para que el organizador pueda seguir escribiendo el DNI sin volver al campo.
    const estadoBusqueda = sessionStorage.getItem(claveEstadoBusqueda);
    if (estadoBusqueda) {
        sessionStorage.removeItem(claveEstadoBusqueda);
        try {
            const posicion = JSON.parse(estadoBusqueda);
            const campoBusqueda = document.getElementById("buscar");
            campoBusqueda.focus();
            campoBusqueda.setSelectionRange(posicion, posicion);
        } catch (error) {
            // Si el estado guardado no es válido, la búsqueda sigue funcionando.
        }
    }

    document.getElementById("buscar").addEventListener("input", function() {

        clearTimeout(temporizadorBusqueda);

        let texto = this.value.trim();
        let posicion = this.selectionStart;

        temporizadorBusqueda = setTimeout(function() {

            let url = new URL(window.location.href);

            if (texto) {
                url.searchParams.set("buscar", texto);
            } else {
                url.searchParams.delete("buscar");
            }

            url.searchParams.set("pagina", "1");
            sessionStorage.setItem(claveEstadoBusqueda, JSON.stringify(posicion));

            window.location.href = url.toString();

        }, 1200);

    });

    </script>

    """
    salida += f"""
    <script>

    function mostrar(seccion) {{

        let resumen = document.getElementById("resumen");

        if(resumen) resumen.style.display = "none";

        if(seccion === "resumen") {{
            if(resumen) resumen.style.display = "block";
        }}
    }}

    window.onload = function() {{
        mostrar("{tab}");
    }}

    </script>
    """     
    cursor.close()
    conn.close()

    return layout(salida)
@organizador_bp.route("/evento/<int:evento_id>/buscar_referencia")
def buscar_referencia(evento_id):

    referencia = request.args.get("referencia", "").strip()

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT i.numero_inscripcion
        FROM pagos p
        JOIN inscripciones i
            ON i.id = p.inscripcion_id
        WHERE i.evento_id = %s
          AND p.referencia_externa = %s
        LIMIT 1
    """, (evento_id, referencia))

    fila = cursor.fetchone()

    cursor.close()
    conn.close()

    if fila:
        return jsonify({
            "ok": True,
            "numero_inscripcion": fila["numero_inscripcion"]
        })

    return jsonify({"ok": False})
@organizador_bp.route("/inscripcion/<numero>/eliminar")
def eliminar_inscripcion(numero):

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
    SELECT id, evento_id
    FROM inscripciones
    WHERE numero_inscripcion = %s
    """, (numero,))

    ins = cursor.fetchone()

    if not ins:
        cursor.close()
        conn.close()
        return "Inscripción no encontrada"
    
    cursor.execute("""
    SELECT COUNT(*) AS total
    FROM pagos
    WHERE inscripcion_id = %s
    AND estado IN ('pagado','aprobado')
    """, (ins["id"],))

    pagos = cursor.fetchone()

    if pagos["total"] > 0:
        cursor.close()
        conn.close()

        return """
        <script>
        alert("No se puede eliminar porque la inscripción tiene un pago registrado.");
        history.back();
        </script>
        """

    # Borrar respuestas
    cursor.execute("""
    DELETE FROM inscripcion_respuestas
    WHERE inscripcion_id = %s
    """, (ins["id"],))

    # Borrar pagos pendientes (si existen)
    cursor.execute("""
    DELETE FROM pagos
    WHERE inscripcion_id = %s
    """, (ins["id"],))

    # Borrar inscripción
    cursor.execute("""
    DELETE FROM inscripciones
    WHERE id = %s
    """, (ins["id"],))

    conn.commit()

    evento_id = ins["evento_id"]

    cursor.close()
    conn.close()

    return redirect(f"/evento/{evento_id}/inscriptos")
@organizador_bp.route("/evento/<int:evento_id>/inscripcion_manual", methods=["GET","POST"])
def inscripcion_manual(evento_id):

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # =========================
    # POST → guardar inscripción
    # =========================
    if request.method == "POST":

        dni = request.form.get("dni")
        nombre = request.form.get("nombre")
        apellido = request.form.get("apellido")
        email = request.form.get("email")
        celular = request.form.get("celular")
        genero = request.form.get("genero")
        fecha_nac = request.form.get("fecha_nac") or None
        distancia_id = request.form.get("distancia_id")
        talle_remera = (request.form.get("talle_remera") or "").strip()

        cursor.execute("""
            SELECT incluye_remera
            FROM distancias
            WHERE id = %s AND evento_id = %s AND activo = 1
        """, (distancia_id, evento_id))
        distancia_manual = cursor.fetchone()
        if not distancia_manual:
            cursor.close()
            conn.close()
            return "La distancia seleccionada no está disponible."

        if distancia_manual["incluye_remera"]:
            if not talle_remera:
                cursor.close()
                conn.close()
                return "<h2>Seleccioná un talle de remera.</h2>"

            cursor.execute("""
                SELECT stock
                FROM stock_remeras
                WHERE evento_id = %s AND UPPER(talle) = UPPER(%s) AND activo = 1
                FOR UPDATE
            """, (evento_id, talle_remera))
            filas_stock = cursor.fetchall()
            comprometidos = obtener_talles_comprometidos(
                cursor, evento_id, bloquear=True
            )
            talle_clave = talle_remera.upper()
            if (
                len(filas_stock) != 1
                or comprometidos[talle_clave] >= filas_stock[0]["stock"]
            ):
                conn.rollback()
                cursor.close()
                conn.close()
                return "<h2>Ese talle no tiene stock disponible.</h2>"
        else:
            talle_remera = None

        # Buscar persona
        cursor.execute("SELECT id FROM personas WHERE dni=%s", (dni,))
        p = cursor.fetchone()

        if p:
            persona_id = p["id"]

            cursor.execute("""
                UPDATE personas
                SET
                    nombre=%s,
                    apellido=%s,
                    email=%s,
                    celular=%s,
                    genero=%s,
                    fecha_nac=%s
                WHERE id=%s
            """, (
                nombre,
                apellido,
                email,
                celular,
                genero,
                fecha_nac,
                persona_id
            ))
        else:
            
            cursor.execute("""
                INSERT INTO personas
                (
                    nombre,
                    apellido,
                    dni,
                    email,
                    celular,
                    genero,
                    fecha_nac
                )
                VALUES (%s,%s,%s,%s,%s,%s,%s)
            """, (
                nombre,
                apellido,
                dni,
                email,
                celular,
                genero,
                fecha_nac
            ))

            persona_id = cursor.lastrowid

        cursor.execute("""
            SELECT id FROM inscripciones
            WHERE persona_id=%s AND evento_id=%s
        """, (persona_id, evento_id))

        if cursor.fetchone():
            cursor.close()
            conn.close()
            return "⚠️ Esta persona ya está inscripta en este evento"    

        cupon_id = None

        codigo_cupon = (request.form.get("cupon") or "").strip().upper()

        if codigo_cupon:
            cupon_id, error_cupon = reservar_uso_cupon(
                cursor, evento_id, codigo_cupon
            )
            if error_cupon == "agotado":
                conn.rollback()
                cursor.close()
                conn.close()
                return "<h2>Este cupón alcanzó el máximo de usos.</h2>"
        # Crear inscripción SIN numero primero
        evento_edad = datos_edad_evento(cursor, evento_id)
        edad = calcular_edad(fecha_nac, INSCRIPCION)
        cursor.execute("""
        INSERT INTO inscripciones
        (
            persona_id,
            evento_id,
            distancia_id,
            estado_pago,
            talle_remera,
            fecha_inscripcion, edad_evento,
            cupon_id
        )
        VALUES (%s,%s,%s,'pendiente',%s,NOW(),%s,%s)
        """, (
            persona_id,
            evento_id,
            distancia_id,
            talle_remera,
            edad,
            cupon_id
        ))

        inscripcion_id = cursor.lastrowid

        cursor.execute("""
        SELECT *
        FROM distancia_campos
        WHERE distancia_id = %s
        """, (distancia_id,))

        campos = cursor.fetchall()

        for campo in campos:

            valor = request.form.get(f"campo_{campo['id']}")

            cursor.execute("""
            INSERT INTO inscripcion_respuestas
            (inscripcion_id, campo_id, valor)
            VALUES (%s,%s,%s)
            """, (
                inscripcion_id,
                campo["id"],
                valor
            ))

        # Generar numero seguro (único)
        numero = f"{evento_id}-{str(inscripcion_id).zfill(8)}"

        # Actualizar numero_inscripcion
        cursor.execute("""
            UPDATE inscripciones
            SET numero_inscripcion=%s
            WHERE id=%s
        """, (numero, inscripcion_id))

        conn.commit()

        cursor.close()
        conn.close()

        return redirect(f"/evento/{evento_id}/inscriptos")
        

    # =========================
    # GET → mostrar formulario
    # =========================
    cursor.execute("""
        SELECT id, nombre, precio, incluye_remera
        FROM distancias
        WHERE evento_id = %s AND activo = 1
    """, (evento_id,))

    distancias = cursor.fetchall()

    opciones = ""
    for d in distancias:
        etiqueta_remera = " - incluye remera" if d["incluye_remera"] else ""
        opciones += f"<option value='{d['id']}'>{d['nombre']} - ${d['precio']}{etiqueta_remera}</option>"

    cursor.execute("""
        SELECT talle, stock
        FROM stock_remeras
        WHERE evento_id = %s AND activo = 1
        ORDER BY FIELD(talle,'XS','S','M','L','XL','XXL','XXXL'), talle
    """, (evento_id,))
    talles_configurados = cursor.fetchall()
    comprometidos = obtener_talles_comprometidos(cursor, evento_id)
    talles_disponibles = [
        t for t in talles_configurados
        if comprometidos[t["talle"].strip().upper()] < t["stock"]
    ]
    opciones_talles = "".join(
        f"<option value='{t['talle']}'>{t['talle']}</option>"
        for t in talles_disponibles
    )

    cursor.close()
    conn.close()

    return layout(f"""
    <h2>➕ Inscripción manual</h2>

    <form method="POST">

    DNI<br>

    <input name="dni" id="dni" style="width:180px">

    <button type="button" onclick="buscarPersona()">
    🔍 Verificar
    </button>

    <div id="mensaje-persona"
        style="margin-top:5px;font-weight:bold"></div>

    <br><br>

    Nombre<br>
    <input name="nombre"><br><br>

    Apellido<br>
    <input name="apellido"><br><br>

    Sexo<br>

    <select name="genero">
        <option value="">Seleccionar</option>
        <option value="M">Masculino</option>
        <option value="F">Femenino</option>
    </select>

    <br><br>

    Fecha nacimiento<br>

    <input
    type="date"
    name="fecha_nac"
    id="fecha_nac"
    onchange="calcularEdad()">

    <br><br>

    Edad<br>

    <input
    id="edad"
    readonly
    style="background:#eee">

    <br><br>

    Email<br>
    <input name="email"><br><br>

    Celular<br>
    <input name="celular"><br><br>

    Distancia<br>
    <select name="distancia_id">
    {opciones}
    </select><br><br>

    Talle de remera (si la distancia incluye remera)<br>
    <select name="talle_remera">
        <option value="">Seleccionar talle</option>
        {opciones_talles}
    </select><br><br>

    <div id="campos-extra"></div>

    <button>Guardar</button>

    </form>

    <script>

    async function buscarPersona(){{

        let dni = document.getElementById("dni").value.trim();

        if(!dni) return;

        let resp = await fetch("/evento/{evento_id}/buscar_persona?dni=" + dni);

        let data = await resp.json();

        if(data.encontrado){{

            document.querySelector("[name='nombre']").value = data.nombre || "";
            document.querySelector("[name='apellido']").value = data.apellido || "";
            document.querySelector("[name='email']").value = data.email || "";
            document.querySelector("[name='celular']").value = data.celular || "";
            document.querySelector("[name='genero']").value = data.genero || "";
            document.getElementById("fecha_nac").value = data.fecha_nac || "";

            calcularEdad();

            if(data.ya_inscripto){{

                document.getElementById("mensaje-persona").innerHTML =
                    "⚠️ Esta persona ya está inscripta en este evento.";

                document.getElementById("mensaje-persona").style.color = "red";

            }}else{{

                document.getElementById("mensaje-persona").innerHTML =
                    "✅ Persona encontrada.";

                document.getElementById("mensaje-persona").style.color = "green";
            }}

        }}else{{

            document.getElementById("mensaje-persona").innerHTML =
                "🟠 Persona no encontrada. Complete los datos manualmente.";

            document.getElementById("mensaje-persona").style.color = "orange";
        }}
    }}

    function calcularEdad(){{

        let fecha = document.getElementById("fecha_nac").value;

        if(!fecha){{
            document.getElementById("edad").value = "";
            return;
        }}

        let nacimiento = new Date(fecha);
        let hoy = new Date();

        let edad = hoy.getFullYear() - nacimiento.getFullYear();

        let mes = hoy.getMonth() - nacimiento.getMonth();

        if(mes < 0 || (mes == 0 && hoy.getDate() < nacimiento.getDate())){{
            edad--;
        }}

        document.getElementById("edad").value = edad;
    }}

    </script>

    <script>

    async function cargarCampos(){{

        let distancia = document.querySelector("[name='distancia_id']").value;

        let contenedor = document.getElementById("campos-extra");

        contenedor.innerHTML = "";

        let resp = await fetch(`/distancia/${{distancia}}/campos_json`);

        let campos = await resp.json();

        campos.forEach(campo => {{

            let html = `<div style="margin-bottom:15px">`;

            html += `<label>${{campo.nombre}}</label><br>`;

            if(campo.tipo == "texto"){{

                html += `
                    <input
                        type="text"
                        name="campo_${{campo.id}}"
                        ${{campo.obligatorio ? "required" : ""}}
                    >
                `;
            }}

            if(campo.tipo == "select"){{

                html += `
                    <select
                        name="campo_${{campo.id}}"
                        ${{campo.obligatorio ? "required" : ""}}
                    >
                `;

                html += `<option value="">Seleccionar</option>`;

                if(campo.opciones){{

                    campo.opciones.split(",").forEach(op => {{

                        html += `
                            <option value="${{op.trim()}}">
                                ${{op.trim()}}
                            </option>
                        `;
                    }});
                }}

                html += `</select>`;
            }}

            html += `</div>`;

            contenedor.innerHTML += html;

        }});

    }}

    document
    .querySelector("[name='distancia_id']")
    .addEventListener("change", cargarCampos);

    window.addEventListener("load", cargarCampos);

    </script>
    
    """)
@organizador_bp.route("/evento/<int:evento_id>/buscar_persona")
def buscar_persona(evento_id):

    dni = request.args.get("dni")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT *
        FROM personas
        WHERE dni=%s
    """,(dni,))

    persona = cursor.fetchone()
    

    if not persona:

        cursor.close()
        conn.close()

        return jsonify({
            "encontrado": False
        })

    cursor.execute("""
        SELECT id
        FROM inscripciones
        WHERE persona_id=%s
        AND evento_id=%s
    """,(persona["id"],evento_id))

    ya = cursor.fetchone() is not None

    cursor.close()
    conn.close()

    return jsonify({

        "encontrado":True,

        "ya_inscripto":ya,

        "nombre":persona["nombre"],

        "apellido":persona["apellido"],

        "email":persona["email"],

        "celular":persona["celular"],

        "sexo":persona["genero"],

        "fecha_nac":str(persona["fecha_nac"])
                     if persona["fecha_nac"]
                     else ""
    })
@organizador_bp.route("/evento/<int:evento_id>/talles_form")
def talles_form(evento_id):

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
    SELECT id, talle, stock, activo
    FROM stock_remeras
    WHERE evento_id = %s
    ORDER BY FIELD(talle,'XS','S','M','L','XL','XXL','XXXL'), talle
    """, (evento_id,))
    remeras = cursor.fetchall()
    comprometidos = obtener_talles_comprometidos(cursor, evento_id)
    for remera in remeras:
        remera["vendidos"] = comprometidos[remera["talle"].strip().upper()]

    cursor.close()
    conn.close()
    
    error = request.args.get("error")

    salida = f"""
    <h2>👕 Stock de remeras</h2>
    """
    if error in {"vendido", "stock_bajo"}:
        salida += """
        <div style="
            background:#ffe6e6;
            color:#900;
            border:1px solid #cc0000;
            padding:10px;
            margin:10px 0;
            border-radius:5px;
            font-weight:bold;">
            ⚠️ Revisá los cambios: el stock no puede ser negativo, duplicar un
            talle ni quedar por debajo de las remeras comprometidas. Las
            inscripciones pendientes reservan stock por 15 días; al vencer,
            se libera automáticamente.
        </div>
        """
    salida += f"""
    <form method="POST" action="/evento/{evento_id}/guardar_stock">

    <table id="tabla_talles"
    border="1"
    cellpadding="8"
    style="border-collapse:collapse">

    <tr style="background:#eee">
        <th>Activo</th>
        <th>Talle</th>
        <th>Stock</th>
        <th>Comprometidas</th>
        <th>Disponibles</th>
        <th>Acción</th>
    </tr>
    """

    for r in remeras:
    
        checked = "checked" if r["activo"] else ""

        libres, faltante = presentacion_disponibilidad(
            r["stock"], r["vendidos"]
        )
        alerta_faltante = ""
        if faltante:
            unidad = "remera" if faltante == 1 else "remeras"
            alerta_faltante = f"""
                <div style="color:#900;font-weight:bold;margin-top:4px;">
                    Faltante de stock: {faltante} {unidad} {r['talle']}
                </div>
            """

        salida += f"""
        <tr>
            <td align="center">
            <input
                type="checkbox"
                name="activo_{r['id']}"
                {checked}>
            </td>

            <td>
                <b>{r['talle']}</b>
                <input type="hidden"
                    name="talle[]"
                    value="{r['talle']}">
            </td>

            <td>
                <input
                    type="number"
                    name="stock_{r['id']}"
                    value="{r['stock']}"
                    min="0"
                    style="width:70px">
            </td>

            <td align="center">
                {r['vendidos']}
            </td>

            <td align="center">
                <b>{libres}</b>
                {alerta_faltante}
            </td>

            <td align="center">

                <button
                    type="button"
                    class="eliminar"
                    title="Desactivar talle conservando el histórico"
                    onclick="eliminarTalle({evento_id},{r['id']})">
                    ⏸️
                </button>

            </td>

        </tr>
        """

    if not remeras:
        salida += """
        <tr>
            <td align="center">
                <input type="checkbox" checked disabled>
            </td>
            <td>
                <input type="text" name="nuevo_talle[]" style="width:80px"
                       placeholder="XS, S, M..." required>
            </td>
            <td>
                <input type="number" name="nuevo_stock[]" value="0" min="0"
                       style="width:70px" required>
            </td>
            <td align="center">0</td>
            <td align="center">0</td>
            <td align="center">Primer talle</td>
        </tr>
        """

    salida += """
    </table>

    <br>

    <button type="button" onclick="agregarTalle()">
    ➕ Agregar talle
    </button>

    &nbsp;

    <button type="submit">
    💾 Guardar cambios
    </button>

    </form>

    <script>

    function agregarTalle(){

        let tabla = document.getElementById("tabla_talles");

        let fila = tabla.insertRow(-1);

        fila.innerHTML = `
        <td align="center">
            <input
                type="checkbox"
                checked
                disabled>
        </td>

        <td>
            <input
                type="text"
                name="nuevo_talle[]"
                style="width:80px"
                required>
        </td>

        <td>
            <input
                type="number"
                name="nuevo_stock[]"
                value="0"
                min="0"
                style="width:70px">
        </td>

        <td align="center">0</td>

        <td align="center">0</td>

        <td align="center">
            <button
                type="button"
                onclick="eliminarFila(this)">
                🗑️
            </button>
        </td>
        `;
    }

    function eliminarTalle(evento,id){

        if(confirm("¿Eliminar este talle?")){

            window.location =
            "/evento/" + evento + "/eliminar_talle/" + id;

        }

    }

    function eliminarFila(btn){

        if(confirm("¿Eliminar este talle?")){
            btn.closest("tr").remove();
        }

    }

    </script>
    """

    return layout(salida,evento_id=evento_id)
@organizador_bp.route("/evento/<int:evento_id>/guardar_stock", methods=["POST"])
def guardar_stock(evento_id):

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
    SELECT id, talle
    FROM stock_remeras
    WHERE evento_id = %s
    FOR UPDATE
    """, (evento_id,))
    talles = cursor.fetchall()
    comprometidos = obtener_talles_comprometidos(
        cursor, evento_id, bloquear=True
    )

    actualizaciones = []
    nombres_existentes = {t["talle"].strip().upper() for t in talles}
    for talle in talles:
        valor_stock = request.form.get(f"stock_{talle['id']}")
        try:
            stock = int(valor_stock)
        except (TypeError, ValueError):
            conn.rollback()
            cursor.close()
            conn.close()
            return redirect(f"/evento/{evento_id}/talles_form?error=stock_bajo")

        cantidad_comprometida = comprometidos[talle["talle"].strip().upper()]
        if stock < 0 or stock < cantidad_comprometida:
            conn.rollback()
            cursor.close()
            conn.close()
            return redirect(f"/evento/{evento_id}/talles_form?error=stock_bajo")

        activo = 1 if request.form.get(f"activo_{talle['id']}") else 0
        actualizaciones.append((stock, activo, talle["id"]))

    nuevos_talles = request.form.getlist("nuevo_talle[]")
    nuevos_stock = request.form.getlist("nuevo_stock[]")
    nuevos = []
    for talle_nuevo, stock_nuevo in zip(nuevos_talles, nuevos_stock):
        talle_nuevo = talle_nuevo.strip().upper()
        if not talle_nuevo:
            continue
        try:
            stock_nuevo = int(stock_nuevo)
        except (TypeError, ValueError):
            stock_nuevo = -1
        if stock_nuevo < 0 or talle_nuevo in nombres_existentes:
            conn.rollback()
            cursor.close()
            conn.close()
            return redirect(f"/evento/{evento_id}/talles_form?error=stock_bajo")
        nombres_existentes.add(talle_nuevo)
        nuevos.append((talle_nuevo, stock_nuevo))

    for stock, activo, talle_id in actualizaciones:
        cursor.execute("""
            UPDATE stock_remeras
            SET stock = %s, activo = %s
            WHERE id = %s AND evento_id = %s
        """, (stock, activo, talle_id, evento_id))

    for talle_nuevo, stock_nuevo in nuevos:
        cursor.execute("""
            INSERT INTO stock_remeras (evento_id, talle, stock, activo)
            VALUES (%s, %s, %s, 1)
        """, (evento_id, talle_nuevo, stock_nuevo))

    # Mantener talles_evento como catálogo histórico: agregar faltantes, nunca
    # borrar opciones antiguas al desactivar un talle.
    cursor.execute("""
        SELECT DISTINCT talle
        FROM stock_remeras
        WHERE evento_id = %s AND activo = 1
    """, (evento_id,))
    for fila in cursor.fetchall():
        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM talles_evento
            WHERE evento_id = %s AND UPPER(talle) = UPPER(%s)
        """, (evento_id, fila["talle"]))
        if cursor.fetchone()["total"] == 0:
            cursor.execute("""
                INSERT INTO talles_evento (evento_id, talle)
                VALUES (%s, %s)
            """, (evento_id, fila["talle"]))
 
    conn.commit() 
    cursor.close() 
    conn.close() 
 
    return redirect(f"/evento/{evento_id}/talles_form")
@organizador_bp.route("/evento/<int:evento_id>/eliminar_talle/<int:id>")
def eliminar_talle(evento_id, id):

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Desactivar el talle sin borrar su configuración histórica.
    cursor.execute("""
    SELECT talle
    FROM stock_remeras
    WHERE id=%s AND evento_id=%s
    FOR UPDATE
    """, (id, evento_id))

    registro = cursor.fetchone()

    if not registro:
        cursor.close()
        conn.close()
        return redirect(f"/evento/{evento_id}/talles_form")

    talle = registro["talle"]

    cursor.execute("""
        UPDATE stock_remeras
        SET activo = 0
        WHERE id = %s AND evento_id = %s
    """, (id, evento_id))
    conn.commit()
    cursor.close()
    conn.close()
    return redirect(f"/evento/{evento_id}/talles_form")
@organizador_bp.route("/corredores")
def ver_corredores():

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT 
            p.id,
            p.nombre,
            p.apellido,
            p.dni,
            p.email,
            p.celular,
            p.ciudad,
            t.nombre AS team
        FROM personas p
        LEFT JOIN teams t ON p.team_id = t.id
        ORDER BY p.apellido, p.nombre
    """)

    corredores = cursor.fetchall()

    cursor.close()
    conn.close()

    salida = "<h1>Corredores registrados</h1>"

    salida += """
    <input type="text" id="buscar" placeholder="Buscar corredor..."
    style="width:300px;padding:6px;margin-bottom:10px">
    """

    salida += """
    <table border="1" cellpadding="6" style="border-collapse:collapse;width:100%" id="tabla_corredores">
    <thead>
    <tr style="background:#eee">
        <th>ID</th>
        <th>Nombre</th>
        <th>Apellido</th>
        <th>DNI</th>
        <th>Email</th>
        <th>Celular</th>
        <th>Ciudad</th>
        <th>Team</th>
        <th>Editar</th>
    </tr>
    </thead>
    <tbody>
    """

    for c in corredores:

        salida += f"""
        <tr>
            <td>{c['id']}</td>
            <td>{c['nombre']}</td>
            <td>{c['apellido']}</td>
            <td>{c['dni']}</td>
            <td>{c['email']}</td>
            <td>{c['celular']}</td>
            <td>{c['ciudad']}</td>
            <td>{c['team'] if c['team'] and c['team'] != 'None' else 'Sin equipo'}</td>
            <td>
            <a href="/corredor/{c['id']}">
            <button>✏️</button>
            </a>
            </td>
        </tr>
        """

    salida += "</tbody></table>"

    salida += """
    <script>

    document.getElementById("buscar").addEventListener("keyup", function(){

        let filtro = this.value.toLowerCase()
        let filas = document.querySelectorAll("#tabla_corredores tbody tr")

        filas.forEach(fila => {

            let texto = fila.innerText.toLowerCase()

            fila.style.display = texto.includes(filtro) ? "" : "none"

        })

    })

    </script>
    """

    return layout(salida)

@organizador_bp.route("/corredor/<int:persona_id>")
def ver_corredor(persona_id):

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # datos del corredor
    cursor.execute("""
    SELECT *
    FROM personas
    WHERE id = %s
    """,(persona_id,))

    corredor = cursor.fetchone()

    if not corredor:
        cursor.close()
        conn.close()
        return layout("<h2>Corredor no encontrado</h2>")

    # inscripciones del corredor
    cursor.execute("""
    SELECT 
        i.id,
        i.numero_inscripcion,
        i.estado_pago,
        d.nombre AS distancia,
        e.nombre AS evento
    FROM inscripciones i
    JOIN distancias d ON i.distancia_id = d.id
    JOIN eventos e ON i.evento_id = e.id
    WHERE i.persona_id = %s
    """,(persona_id,))

    inscripciones = cursor.fetchall()

    cursor.close()
    conn.close()

    salida = f"<h1>{corredor['nombre']} {corredor['apellido']}</h1>"

    salida += "<h2>Inscripciones</h2>"

    salida += "<table border=1 cellpadding=6>"
    salida += """
    <tr>
        <th>Evento</th>
        <th>Distancia</th>
        <th>Estado</th>
    </tr>
    """

    for i in inscripciones:

        salida += f"""
        <tr>
            <td>{i['evento']}</td>
            <td>{i['distancia']}</td>
            <td>{i['estado_pago']}</td>
        </tr>
        """

    salida += "</table>"

    return layout(salida)

@organizador_bp.route("/organizador")
def panel_organizador():
    from flask import request, session
    if "organizador_id" not in session:
        return redirect("/login")

    organizador_id = session.get("organizador_id")
    evento_id = request.args.get("evento_id")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT id, nombre, fecha, lugar, imagen
        FROM eventos
        WHERE activo = 1 AND organizador_id = %s
        ORDER BY fecha
    """, (organizador_id,))        

    eventos = cursor.fetchall()

    cursor.close()
    conn.close()
    
    mensaje = ""

    if request.args.get("ok") == "evento_creado":
        mensaje = """
        <div style="
            background:#d4edda;
            color:#155724;
            padding:10px;
            border-radius:5px;
            margin-bottom:15px;
        ">
            ✅ Evento creado correctamente
        </div>
        """
    
  
    salida = mensaje + f"""
    <h1>Panel del organizador</h1>
    """

    salida += """
    <a href="/organizador/nuevo_evento">
    <button style='padding:10px 15px;margin-bottom:20px'>
    ➕ Nuevo evento
    </button>
    </a>
    """

    salida += "<h2>Eventos activos</h2>"

    salida += """
    <div style='
        display:flex;
        flex-wrap:wrap;
        gap:25px;
        justify-content:flex-start;
    '>
    """

    for e in eventos:

        imagen = f"/evento_imagen/{e['imagen']}" if e["imagen"] else "/static/logo.png"

        salida += f"""
        <div style="
            width:300px;
            background:#f8f8f8;
            border-radius:12px;
            overflow:hidden;
            box-shadow:0 4px 10px rgba(0,0,0,0.15);
            display:flex;
            flex-direction:column;
        ">

            <img src="{imagen}" style="
                width:100%;
                height:180px;
                object-fit:cover;
            ">

            <div style="padding:15px; display:flex; flex-direction:column; flex-grow:1;">

                <b style="font-size:18px; margin-bottom:8px;">
                    {e['nombre']}
                </b>

                <div style="font-size:14px; color:#555;">
                    📅 {e['fecha']}<br>
                    📍 {e['lugar']}
                </div>

                <div style="margin-top:auto; text-align:center;">
                    <a href="/evento/{e['id']}/panel">
                        <button style="
                            margin-top:15px;
                            padding:10px;
                            width:100%;
                            background:#222;
                            color:white;
                            border:none;
                            border-radius:6px;
                            cursor:pointer;
                        ">
                            Entrar al panel
                        </button>
                    </a>
                </div>

            </div>

        </div>
        """

    salida += "</div>"

  

    return layout(salida, evento_id=evento_id, eventos=eventos)

@organizador_bp.route("/organizador/nuevo_evento", methods=["GET","POST"])
def nuevo_evento():

    from flask import session, redirect

    # 🔐 PROTEGER RUTA
    if "organizador_id" not in session:
        return redirect("/login")
    salida = ""

    if request.method == "GET":

        salida += """
    <h1>Crear nuevo evento</h1>

    <form method="POST" enctype="multipart/form-data">

    Nombre del evento<br>
    <input type="text" name="nombre" style="width:350px" required>

    <br><br>

    Fecha<br>
    <input type="date" name="fecha" required>

    <br><br>
    {selector_criterio()}

    Hora<br>
    <input type="time" name="hora"
    value="{{ evento.hora[:5] if evento.hora else '' }}">

    <br><br>

    Lugar<br>
    <input type="text" name="lugar" style="width:350px" required>

    <br><br>

    Provincia<br>
    <input type="text" name="provincia" style="width:350px">

    <br><br>

    Flyer del evento<br>
    <input type="file" name="imagen" accept="image/*" onchange="previewImagen(event)">

    <br><br>

    <img id="preview" style="max-width:400px;display:none;border-radius:8px">
    <small>Imagen promocional de la carrera</small>

    <br><br>

    <h3>📄 Documentos del evento</h3>

    <label>
    <input type="checkbox" name="reglamento_activo" value="1">
    Activar Reglamento
    </label>
    <br>
    <input type="file" name="reglamento_archivo" accept=".pdf,.txt">

    <br><br>

    <label>
    <input type="checkbox" name="deslinde_activo" value="1">
    Activar Deslinde
    </label>
    <br>
    <input type="file" name="deslinde_archivo" accept=".pdf,.txt">

    <br><br>

    <button type="submit">Crear evento</button>

    </form>

    <script>
    function previewImagen(event){

        let reader = new FileReader()

        reader.onload = function(){

            let img = document.getElementById("preview")

            img.src = reader.result
            img.style.display = "block"

        }

        reader.readAsDataURL(event.target.files[0])
    }
    </script>
    """
        return layout(salida)

    # --------- cuando se envía el formulario ---------

    nombre = request.form["nombre"]
    fecha = request.form["fecha"]
    criterio = criterio_formulario(request.form.get("criterio_edad") or INSCRIPCION)
    hora = request.form["hora"]
    lugar = request.form["lugar"]
    provincia = request.form["provincia"]

    # -------- subir mapa --------

    archivo = request.files.get("imagen")
    imagen = None

    # -------- documentos --------

    reglamento_activo = 1 if request.form.get("reglamento_activo") else 0
    deslinde_activo = 1 if request.form.get("deslinde_activo") else 0

    reglamento_archivo = None
    deslinde_archivo = None

    doc1 = request.files.get("reglamento_archivo")
    if doc1 and doc1.filename:
        reglamento_archivo = guardar_archivo(doc1, "documentos")

    doc2 = request.files.get("deslinde_archivo")
    if doc2 and doc2.filename:
        deslinde_archivo = guardar_archivo(doc2, "documentos")

    if archivo and archivo.filename:
        imagen = guardar_archivo(archivo, "eventos")

    # -------- guardar evento --------

    conn = get_db_connection()
    cursor = conn.cursor()
    
    from flask import session
    organizador_id = session["organizador_id"]

    cursor.execute("""
    INSERT INTO eventos
    (
    nombre,
    fecha,
    hora,
    lugar,
    provincia,
    imagen,
    organizador_id,
    estado,
    activo,
    reglamento_activo,
    reglamento_archivo,
    deslinde_activo,
    deslinde_archivo
    )
    VALUES
    (%s,%s,%s,%s,%s,%s,%s,'cerrado',1,%s,%s,%s,%s)
    """, (
    nombre,
    fecha,
    hora,
    lugar,
    provincia,
    imagen,
    organizador_id,
    reglamento_activo,
    reglamento_archivo,
    deslinde_activo,
    deslinde_archivo
    ))

    evento_nuevo_id = cursor.lastrowid
    if columna_disponible(cursor):
        cursor.execute("UPDATE eventos SET criterio_edad=%s WHERE id=%s", (criterio, evento_nuevo_id))
    elif criterio != INSCRIPCION:
        conn.rollback()
        cursor.close()
        conn.close()
        return "Aplicá la migración de criterio de edad antes de guardar.", 400

    conn.commit()

    cursor.close()
    conn.close()

    return redirect("/organizador?ok=evento_creado")
    
@organizador_bp.route("/evento/<int:evento_id>/toggle_inscripciones")
def toggle_inscripciones(evento_id):

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # ver estado actual
    cursor.execute("SELECT estado FROM eventos WHERE id = %s", (evento_id,))
    evento = cursor.fetchone()

    if evento["estado"] == "abierto":
        nuevo_estado = "cerrado"
    else:
        nuevo_estado = "abierto"

    cursor.execute(
        "UPDATE eventos SET estado = %s WHERE id = %s",
        (nuevo_estado, evento_id)
    )

    conn.commit()

    cursor.close()
    conn.close()

    return f"""
    <script>
    window.location.href="/evento/{evento_id}/panel"
    </script>
 
    """

@organizador_bp.route("/evento/<int:evento_id>/distancias", methods=["GET","POST"])
def administrar_distancias(evento_id):

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # ---------- crear distancia ----------
    if request.method == "POST":

        accion = request.form.get("accion")

        # ELIMINAR
        if accion == "eliminar":
            distancia_id = request.form.get("distancia_id")

            cursor.execute("""
                UPDATE distancias
                SET activo = 0
                WHERE id = %s AND evento_id = %s
            """, (distancia_id, evento_id))

            conn.commit()
            return redirect(request.url)

        # CREAR
        nombre = request.form.get("nombre")
        cupo = request.form.get("cupo", 200)
        precio = request.form.get("precio", 0)

        fecha_inicio = request.form.get("fecha_inicio")
        fecha_fin = request.form.get("fecha_fin")

        incluye_remera = int(request.form.get("incluye_remera", 0))
        es_gratis = int(request.form.get("es_gratis", 0))
        validar_edad = 1 if request.form.get("validar_edad") else 0
        edad_min = request.form.get("edad_min")
        edad_max = request.form.get("edad_max")

        if not validar_edad:
            edad_min = None
            edad_max = None

        if not nombre:
            return "Error: falta nombre"

        # ✅ INSERT REAL
        cursor.execute("""
        INSERT INTO distancias
        (evento_id, nombre, cupo, precio,
        fecha_inicio_inscripcion,
        fecha_fin_inscripcion,
        incluye_remera,
        es_gratis,
        validar_edad,
        edad_min,
        edad_max)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """, (
            evento_id,
            nombre,
            cupo,
            precio,
            fecha_inicio,
            fecha_fin,
            incluye_remera,
            es_gratis,
            validar_edad,
            edad_min,
            edad_max
        ))
        
        conn.commit()

        return redirect(request.url)
    
        
    # ---------- listar distancias ----------
    cursor.execute("""
        SELECT id, nombre, cupo, precio
        FROM distancias
        WHERE evento_id = %s
        AND activo = 1
        ORDER BY id
    """, (evento_id,))

    distancias = cursor.fetchall()

    cursor.close()
    conn.close()
    
          
    salida = "<h1>Distancias del evento</h1>"

    salida += """
    <form method="POST">

    Nombre<br>
    <input type="text" name="nombre" placeholder="10K competitiva" required><br><br>

    Cupo<br>
    <input type="number" name="cupo" value="200"><br><br>

    Precio<br>
    <input type="number" id="precio" name="precio" value="0"><br><br>

    Inicio inscripción<br>
    <input type="date" name="fecha_inicio"><br><br>

    Fin inscripción<br>
    <input type="date" name="fecha_fin"><br><br>

    Incluye remera<br>
    <select name="incluye_remera">
        <option value="0">No</option>
        <option value="1">Sí</option>
    </select><br><br>

    ¿Es gratis?<br>
    <select name="es_gratis" id="gratis">
        <option value="0">No</option>
        <option value="1">Sí</option>
    </select><br><br>
    <br><br>

    <label><b>Validar edad</b></label><br>
    <input type="checkbox" name="validar_edad" value="1">

    <br><br>

    Edad mínima<br>
    <input type="number" name="edad_min"><br><br>

    Edad máxima<br>
    <input type="number" name="edad_max"><br><br>
    
    <button type="submit">Agregar competencia</button>

    </form>

    <script>

    function controlarPrecio(){

        let gratis = document.getElementById("gratis")
        let precio = document.getElementById("precio")

        if(gratis.value == "1"){
            precio.value = 0
            precio.disabled = true
        }else{
            precio.disabled = false
        }

    }

    document.getElementById("gratis").addEventListener("change", controlarPrecio)

    window.onload = controlarPrecio

    </script>
    """

    salida += "<h2>Competencias creadas</h2>"

    salida += "<table border='1' cellpadding='6'>"
    salida += """
    <tr>
        <th>Nombre</th>
        <th>Cupo</th>
        <th>Precio</th>
        <th>Campos</th>
        <th>Eliminar</th>
    </tr>
    """

    for d in distancias:

        salida += f"""
            <tr>
                <td>{d['nombre']}</td>
                <td>{d['cupo']}</td>
                <td>{d['precio']}</td>

                <td>
                    <a href="/distancia/{d['id']}/campos"
                    style="
                        background:#1976d2;
                        color:white;
                        padding:6px 10px;
                        border-radius:6px;
                        text-decoration:none;
                        display:inline-block;
                    ">
                        ⚙️ Campos
                    </a>
                </td>
                
                <td>
                    <form method="POST" style="display:inline;">
                        <input type="hidden" name="accion" value="eliminar">
                        <input type="hidden" name="distancia_id" value="{d['id']}">
                        <button onclick="return confirm('¿Eliminar distancia?')">
                            ❌
                        </button>
                    </form>
                </td>
            </tr>
            """
        

    salida += "</table>"
    return layout(salida, evento_id=evento_id)
@organizador_bp.route("/distancia/<int:distancia_id>/campos_json")
def campos_json(distancia_id):

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
    SELECT *
    FROM distancia_campos
    WHERE distancia_id = %s
    ORDER BY id
    """, (distancia_id,))

    campos = cursor.fetchall()

    cursor.close()
    conn.close()

    return jsonify(campos)
@organizador_bp.route("/evento/<int:evento_id>/talles", methods=["POST"])
def guardar_talles(evento_id):

    if "organizador_id" not in session:
        return redirect("/login")
    
    talles = request.form.get("talles", "")
    lista = [t.strip().upper() for t in talles.split(",") if t.strip()]

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("DELETE FROM talles_evento WHERE evento_id = %s", (evento_id,))

    for t in lista:
        cursor.execute("""
        INSERT INTO talles_evento (evento_id, talle)
        VALUES (%s, %s)
        """, (evento_id, t))

    conn.commit()
    cursor.close()
    conn.close()
    return redirect(f"/evento/{evento_id}/talles_form")
    
@organizador_bp.route("/distancia/<int:distancia_id>/campos", methods=["GET","POST"])
def campos_distancia(distancia_id):

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # -------------------------
    # CREAR CAMPO
    # -------------------------
    if request.method == "POST":

        nombre = request.form.get("nombre")
        tipo = request.form.get("tipo")
        obligatorio = 1 if request.form.get("obligatorio") else 0
        opciones = request.form.get("opciones")

        cursor.execute("""
        INSERT INTO distancia_campos
        (distancia_id, nombre, tipo, obligatorio, opciones)
        VALUES (%s,%s,%s,%s,%s)
        """, (
            distancia_id,
            nombre,
            tipo,
            obligatorio,
            opciones
        ))

        conn.commit()

        return redirect(request.url)

    # -------------------------
    # DISTANCIA
    # -------------------------
    cursor.execute("""
    SELECT *
    FROM distancias
    WHERE id = %s
    """, (distancia_id,))

    distancia = cursor.fetchone()

    # -------------------------
    # CAMPOS
    # -------------------------
    cursor.execute("""
    SELECT *
    FROM distancia_campos
    WHERE distancia_id = %s
    ORDER BY id DESC
    """, (distancia_id,))

    campos = cursor.fetchall()

    cursor.close()
    conn.close()

    salida = f"""
    <h1>
    ⚙️ Campos extra
    </h1>

    <h3>{distancia['nombre']}</h3>

    <form method="POST">

    Nombre campo<br>
    <input type="text" name="nombre" required><br><br>

    Tipo<br>
    <select name="tipo">

        <option value="texto">
            Texto
        </option>

        <option value="select">
            Select
        </option>

    </select>

    <br><br>

    Opciones (solo select)<br>
    <input 
        type="text"
        name="opciones"
        placeholder="XS,S,M,L"
    >

    <br><br>

    <label>
        <input type="checkbox" name="obligatorio">
        Obligatorio
    </label>

    <br><br>

    <button>
        Guardar campo
    </button>

    </form>

    <hr>

    <table border="1" cellpadding="6">

    <tr>
        <th>Nombre</th>
        <th>Tipo</th>
        <th>Obligatorio</th>
        <th>Acciones</th>
    </tr>
    """

    for c in campos:

        salida += f"""
        <tr>
            <td>{c['nombre']}</td>
            <td>{c['tipo']}</td>
            <td>{"✅" if c['obligatorio'] else "❌"}</td>

            <td>
                <a href="/campo/{c['id']}/editar">
                    <button type="button">✏️ Editar</button>
                </a>
            </td>

        </tr>
        """

    salida += "</table>"

    return layout(salida)
@organizador_bp.route("/campo/<int:campo_id>/editar", methods=["GET","POST"])
def editar_campo(campo_id):

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Buscar campo
    cursor.execute("""
    SELECT *
    FROM distancia_campos
    WHERE id = %s
    """, (campo_id,))

    campo = cursor.fetchone()

    if not campo:
        cursor.close()
        conn.close()
        return "Campo no encontrado"

    distancia_id = campo["distancia_id"]

    # -------------------------
    # GUARDAR CAMBIOS
    # -------------------------
    if request.method == "POST":

        nombre = request.form.get("nombre")
        tipo = request.form.get("tipo")
        obligatorio = 1 if request.form.get("obligatorio") else 0
        opciones = request.form.get("opciones")

        cursor.execute("""
        UPDATE distancia_campos
        SET
            nombre = %s,
            tipo = %s,
            obligatorio = %s,
            opciones = %s
        WHERE id = %s
        """, (
            nombre,
            tipo,
            obligatorio,
            opciones,
            campo_id
        ))

        conn.commit()

        cursor.close()
        conn.close()

        return redirect(
            f"/distancia/{distancia_id}/campos"
        )

    cursor.close()
    conn.close()

    # -------------------------
    # FORMULARIO
    # -------------------------

    salida = f"""
    <h1>✏️ Editar campo extra</h1>

    <form method="POST">

        Nombre del campo<br>

        <input
            type="text"
            name="nombre"
            value="{campo['nombre']}"
            required
        >

        <br><br>

        Tipo<br>

        <select name="tipo">

            <option
                value="texto"
                {"selected" if campo['tipo'] == "texto" else ""}
            >
                Texto
            </option>

            <option
                value="select"
                {"selected" if campo['tipo'] == "select" else ""}
            >
                Select
            </option>

        </select>

        <br><br>

        Opciones (solo para select)<br>

        <input
            type="text"
            name="opciones"
            value="{campo['opciones'] or ''}"
            placeholder="XS,S,M,L"
        >

        <br><br>

        <label>

            <input
                type="checkbox"
                name="obligatorio"
                {"checked" if campo['obligatorio'] else ""}
            >

            Obligatorio

        </label>

        <br><br>

        <button type="submit">
            💾 Guardar cambios
        </button>

        <a href="/distancia/{distancia_id}/campos">
            <button type="button">
                Cancelar
            </button>
        </a>

    </form>
    """

    return layout(salida)
@organizador_bp.route("/inscripcion/<numero>", methods=["GET","POST"])
def editar_inscripcion(numero):

    if not session.get("organizador_id"):
        return "Acceso denegado", 403

    salida = ""
    tab = request.args.get("tab", "resumen")

    mensaje = ""
    if request.args.get("ok"):
        mensaje = """
        <div style="
            background:#d4edda;
            color:#155724;
            padding:10px;
            border-radius:5px;
            margin-bottom:15px;
        ">
            ✔ Cambios guardados correctamente
        </div>
        """
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT i.id FROM inscripciones i
        JOIN eventos e ON e.id = i.evento_id
        WHERE i.numero_inscripcion = %s AND e.organizador_id = %s
    """, (numero, session["organizador_id"]))
    if not cursor.fetchone():
        cursor.close()
        conn.close()
        return "Acceso denegado", 403

    def cerrar_recursos_edicion():
        import logging

        try:
            cursor.close()
        except Exception:
            logging.exception("No se pudo cerrar el cursor de edición")
        try:
            conn.close()
        except Exception:
            logging.exception("No se pudo cerrar la conexión de edición")

    # -------------------------
    # GUARDAR CAMBIOS
    # -------------------------
    if request.method == "POST":
        try:

            accion = request.form.get("accion")

            if accion == "marcar_pagado":
                cursor.execute("""
                    SELECT i.id, i.evento_id, i.estado_pago, d.incluye_remera
                    FROM inscripciones i
                    JOIN distancias d ON d.id = i.distancia_id
                    WHERE i.numero_inscripcion = %s
                """, (numero,))
                pago_inscripcion = cursor.fetchone()
                if not pago_inscripcion:
                    cursor.close()
                    conn.close()
                    return "Inscripción no encontrada"

                if pago_inscripcion["incluye_remera"]:
                    talles = obtener_talles_inscripcion(cursor, pago_inscripcion["id"])
                    disponible, _motivo = validar_stock_talles(
                        cursor,
                        pago_inscripcion["evento_id"],
                        talles,
                        excluir_inscripcion_id=pago_inscripcion["id"],
                        permitir_inactivos=contar_seleccionados(talles),
                    ) if talles else (False, "sin_configuracion")
                    if not disponible:
                        conn.rollback()
                        cursor.close()
                        conn.close()
                        return """
                        <h2>No hay stock suficiente para confirmar esta inscripción.</h2>
                        <p>El talle existente se conserva; verificá el stock antes de marcar el pago.</p>
                        """

                cursor.execute("""
                UPDATE inscripciones
                SET estado_pago = 'pagado'
                WHERE numero_inscripcion = %s
                """, (numero,))


                conn.commit()

                cerrar_recursos_edicion()

                return redirect(f"/inscripcion/{numero}?ok=1")

            # -------------------------
            # REGISTRAR PAGO MANUAL
            # -------------------------


            nombre = request.form["nombre"]
            apellido = request.form["apellido"]
            dni = request.form["dni"]
            email = request.form["email"]
            celular = request.form.get("celular")
            ciudad = request.form.get("ciudad")
            fecha_nac = request.form.get("fecha_nac") or None
            instagram = request.form.get("instagram")
            facebook = request.form.get("facebook")
            strava = request.form.get("strava")
            genero = request.form.get("genero")
            talle = request.form.get("talle_remera")
            team_id = request.form.get("team_id")

            if not team_id or team_id == "None":
                team_id = None
            else:
                team_id = int(team_id)
            team_nombre = request.form.get("team_input","").strip().upper()

            team_nombre = " ".join(team_nombre.split())
            dorsal = request.form.get("dorsal") or None
            distancia_id = request.form.get("distancia_id")

            # Compartir el bloqueo del evento con la asignación masiva.
            cursor.execute("SELECT evento_id FROM inscripciones WHERE numero_inscripcion=%s", (numero,))
            evento_edicion = cursor.fetchone()
            if not evento_edicion:
                conn.rollback()
                cerrar_recursos_edicion()
                return "Inscripción no encontrada", 404
            cursor.execute("SELECT id FROM eventos WHERE id=%s FOR UPDATE", (evento_edicion["evento_id"],))
            cursor.fetchone()

            cursor.execute("""
            SELECT id, evento_id, persona_id, distancia_id, estado_pago,
                   fecha_inscripcion, talle_remera
            FROM inscripciones
            WHERE numero_inscripcion = %s
            FOR UPDATE
            """, (numero,))

            ins = cursor.fetchone()

            evento_id = ins["evento_id"]
            inscripcion_id = ins["id"]
            distancia_anterior = ins["distancia_id"]
            estado_pago = ins["estado_pago"]

            # -------------------------
            # CARGAR PARTICIPANTES INSCRIPCIÓN
            # -------------------------

            cursor.execute("""
            SELECT
                ip.orden,
                ip.persona_id,
                ip.talle_remera,
                p.nombre,
                p.apellido,
                p.dni,
                p.fecha_nac,
                p.genero
            FROM inscripcion_participantes ip
            JOIN personas p ON p.id = ip.persona_id
            WHERE ip.inscripcion_id = %s
            ORDER BY ip.orden
            """, (inscripcion_id,))

            participantes_inscripcion = cursor.fetchall()

            talles_adicionales = []

            if not distancia_id:
                distancia_id = ins["distancia_id"]

            cursor.execute("""
                SELECT incluye_remera, participantes_por_inscripcion, activo
                FROM distancias
                WHERE id = %s AND evento_id = %s
                  AND (activo = 1 OR id = %s)
            """, (distancia_id, evento_id, ins["distancia_id"]))
            distancia_seleccionada = cursor.fetchone()
            if not distancia_seleccionada:
                conn.rollback()
                cursor.close()
                conn.close()
                return "La distancia seleccionada no está disponible."

            participantes_requeridos = int(
                distancia_seleccionada.get("participantes_por_inscripcion") or 1
            )
            requiere_segundo = participantes_requeridos >= 2
            incluye_remera_seleccionada = bool(
                distancia_seleccionada.get("incluye_remera")
            )

            participante2_form = None
            persona2_existente = None
            persona2_cambios_datos = False

            def normalizar_valor_persona(valor):
                if hasattr(valor, "strftime"):
                    return valor.strftime("%Y-%m-%d")
                return "" if valor is None else str(valor).strip()

            if requiere_segundo:
                import re

                dni_principal = re.sub(r"\D", "", (dni or ""))
                dni2 = re.sub(
                    r"\D", "", request.form.get("participante_dni_2", "") or ""
                )
                nombre2 = (request.form.get("participante_nombre_2") or "").strip().upper()
                apellido2 = (request.form.get("participante_apellido_2") or "").strip().upper()
                genero2 = (request.form.get("participante_genero_2") or "").strip().upper()
                fecha_nac2_texto = (
                    request.form.get("participante_fecha_nac_2") or ""
                ).strip()
                talle2 = (
                    request.form.get("participante_talle_remera_2") or ""
                ).strip() or None

                if dni2 == dni_principal:
                    conn.rollback()
                    cursor.close()
                    conn.close()
                    return "El DNI del participante 2 debe ser distinto al del participante 1."
                if not dni2.isdigit() or not 7 <= len(dni2) <= 8:
                    conn.rollback()
                    cursor.close()
                    conn.close()
                    return "Ingresá un DNI válido para el participante 2."
                if not nombre2 or not apellido2 or genero2 not in ("M", "F"):
                    conn.rollback()
                    cursor.close()
                    conn.close()
                    return "Completá nombre, apellido y género del participante 2."
                try:
                    fecha_nac2 = datetime.strptime(
                        fecha_nac2_texto, "%Y-%m-%d"
                    ).date()
                except (TypeError, ValueError):
                    conn.rollback()
                    cursor.close()
                    conn.close()
                    return "Ingresá una fecha de nacimiento válida para el participante 2."
                if incluye_remera_seleccionada and not talle2:
                    conn.rollback()
                    cursor.close()
                    conn.close()
                    return "Seleccioná el talle de remera del participante 2."

                cursor.execute("""
                    SELECT id, nombre, apellido, dni, fecha_nac, genero
                    FROM personas
                    WHERE dni = %s
                    LIMIT 1
                    FOR UPDATE
                """, (dni2,))
                persona2_existente = cursor.fetchone()
                if persona2_existente:
                    if persona2_existente["id"] == ins["persona_id"]:
                        conn.rollback()
                        cursor.close()
                        conn.close()
                        return "El DNI del participante 2 debe corresponder a otra persona."
                    cursor.execute("""
                        SELECT COUNT(DISTINCT i.id) AS total
                        FROM inscripciones i
                        LEFT JOIN inscripcion_participantes ip
                          ON ip.inscripcion_id = i.id
                        WHERE i.id <> %s
                          AND (i.persona_id = %s OR ip.persona_id = %s)
                    """, (
                        inscripcion_id,
                        persona2_existente["id"],
                        persona2_existente["id"],
                    ))
                    persona2_compartida = cursor.fetchone()["total"] > 0
                    cambios_persona2 = any(
                        normalizar_valor_persona(persona2_existente.get(campo))
                        != normalizar_valor_persona(valor)
                        for campo, valor in {
                            "nombre": nombre2,
                            "apellido": apellido2,
                            "fecha_nac": fecha_nac2,
                            "genero": genero2,
                        }.items()
                    )
                    persona2_cambios_datos = cambios_persona2
                    if persona2_compartida and cambios_persona2:
                        conn.rollback()
                        cursor.close()
                        conn.close()
                        return (
                            "El participante 2 ya está vinculado a otras "
                            "inscripciones; no se modificaron sus datos personales."
                        )
                participante2_form = {
                    "dni": dni2,
                    "nombre": nombre2,
                    "apellido": apellido2,
                    "genero": genero2,
                    "fecha_nac": fecha_nac2,
                    "talle_remera": talle2 if incluye_remera_seleccionada else None,
                }

            team_id = request.form.get("team_id")
            team_nombre = request.form.get("team_input","").strip().upper()

            # normalizar
            if team_id in ["", "None", None]:
                team_id = None
            else:
                team_id = int(team_id)

            team_nombre = " ".join(team_nombre.split())

            # si no hay ID pero hay nombre → buscar o crear
            if not team_id and team_nombre:

                cursor.execute(
                    "SELECT id FROM teams WHERE nombre=%s",
                    (team_nombre,)
                )
                t = cursor.fetchone()

                if t:
                    team_id = t["id"]
                else:
                    cursor.execute(
                        "INSERT INTO teams (nombre,organizador_id) VALUES (%s,%s)",
                        (team_nombre,1)
                    )
                    team_id = cursor.lastrowid

            # No modificar la ficha global de una persona si comparte otras
            # inscripciones y el formulario intenta cambiar sus datos.
            principal_compartido = False
            cursor.execute("""
                SELECT nombre, apellido, dni, email, celular, ciudad, instagram,
                       facebook, strava, fecha_nac, genero, team_id
                FROM personas
                WHERE id = %s
                FOR UPDATE
            """, (ins["persona_id"],))
            persona_principal_actual = cursor.fetchone()
            if persona_principal_actual:
                datos_principales_nuevos = {
                    "nombre": nombre,
                    "apellido": apellido,
                    "dni": dni,
                    "email": email,
                    "celular": celular,
                    "ciudad": ciudad,
                    "instagram": instagram,
                    "facebook": facebook,
                    "strava": strava,
                    "fecha_nac": fecha_nac,
                    "genero": genero,
                    "team_id": team_id,
                }

                cambio_datos_principal = any(
                    normalizar_valor_persona(persona_principal_actual.get(campo))
                    != normalizar_valor_persona(valor)
                    for campo, valor in datos_principales_nuevos.items()
                )
                cursor.execute("""
                    SELECT COUNT(DISTINCT i.id) AS total
                    FROM inscripciones i
                    LEFT JOIN inscripcion_participantes ip
                      ON ip.inscripcion_id = i.id
                    WHERE i.id <> %s
                      AND (i.persona_id = %s OR ip.persona_id = %s)
                """, (inscripcion_id, ins["persona_id"], ins["persona_id"]))
                principal_compartido = cursor.fetchone()["total"] > 0
                if principal_compartido and cambio_datos_principal:
                    conn.rollback()
                    cursor.close()
                    conn.close()
                    return (
                        "No se pueden cambiar los datos personales de este corredor "
                        "desde una inscripción compartida."
                    )

            if not principal_compartido:
                cursor.execute("""
                UPDATE personas
                SET nombre=%s,
                    apellido=%s,
                    dni=%s,
                    email=%s,
                    celular=%s,
                    ciudad=%s,
                    instagram=%s,
                    facebook=%s,
                    strava=%s,
                    fecha_nac=%s,
                    genero=%s,
                    team_id=%s
                WHERE id = (
                    SELECT persona_id
                    FROM inscripciones
                    WHERE numero_inscripcion=%s
                )
                """,(
                    nombre,apellido,dni,email,celular,ciudad,
                    instagram,facebook,strava,fecha_nac,
                    genero,team_id,numero
                ))

            # -------------------------
            # GUARDAR PARTICIPANTES ADICIONALES
            # -------------------------

            for participante in participantes_inscripcion:

                orden = participante["orden"]
                if orden <= 1:
                    continue

                if orden == 2:
                    # La persona y la relación del segundo corredor se resuelven
                    # por DNI más abajo, incluso si todavía no existe la fila.
                    # Si la distancia seleccionada es individual, la relación
                    # se elimina más adelante, después de superar las validaciones.
                    if requiere_segundo:
                        talles_adicionales.append(
                            (orden, participante2_form["talle_remera"])
                        )
                    continue

                if not requiere_segundo:
                    # Al pasar a individual se conserva el registro histórico del
                    # participante adicional, pero deja de comprometer remera.
                    talles_adicionales.append((orden, None))
                    continue

                persona_id = request.form.get(
                    f"participante_id_{orden}"
                )

                nombre_participante = request.form.get(
                    f"participante_nombre_{orden}", ""
                ).strip().upper()

                apellido_participante = request.form.get(
                    f"participante_apellido_{orden}", ""
                ).strip().upper()

                dni_participante = request.form.get(
                    f"participante_dni_{orden}", ""
                ).strip()

                genero_participante = request.form.get(
                    f"participante_genero_{orden}"
                )

                fecha_nac_participante = request.form.get(
                    f"participante_fecha_nac_{orden}"
                ) or None

                talle_participante = request.form.get(
                    f"participante_talle_remera_{orden}"
                )
                talles_adicionales.append((orden, talle_participante))

                # -------------------------
                # ACTUALIZAR DATOS PERSONALES
                # -------------------------

                if persona_id:

                    cursor.execute("""
                    UPDATE personas
                    SET nombre=%s,
                        apellido=%s,
                        dni=%s,
                        fecha_nac=%s,
                        genero=%s
                    WHERE id=%s
                    """, (
                        nombre_participante,
                        apellido_participante,
                        dni_participante,
                        fecha_nac_participante,
                        genero_participante,
                        persona_id
                    ))

            if requiere_segundo and not any(
                participante.get("orden") == 2
                for participante in participantes_inscripcion
            ):
                talles_adicionales.append(
                    (2, participante2_form["talle_remera"])
                )

            # Validar cambios de talle hechos desde la edición del organizador.
            distancia_remera = distancia_seleccionada
            if distancia_remera and distancia_remera["incluye_remera"]:
                talles_nuevos = [talle]
                if requiere_segundo:
                    talles_nuevos.extend(
                        t for _, t in talles_adicionales
                    )
                if any(not (t or "").strip() for t in talles_nuevos):
                    conn.rollback()
                    cursor.close()
                    conn.close()
                    return "<h2>Seleccioná un talle para cada participante.</h2>"

                talles_anteriores = obtener_talles_inscripcion(cursor, inscripcion_id)
                disponible, motivo = validar_cambio_stock_talles(
                    cursor,
                    evento_id,
                    talles_nuevos,
                    talles_anteriores,
                    excluir_inscripcion_id=inscripcion_id,
                )
                if not disponible:
                    conn.rollback()
                    cursor.close()
                    conn.close()
                    mensaje = (
                        "El talle está desactivado para asignaciones nuevas."
                        if motivo == "inactivo"
                        else "No hay stock suficiente para esos talles."
                    )
                    return f"<h2>{mensaje}</h2>"

            elif distancia_remera:
                talle = None
                talles_adicionales = [
                    (orden, None) for orden, _ in talles_adicionales
                ]

            if requiere_segundo:
                if persona2_existente:
                    persona2_id = persona2_existente["id"]
                    if persona2_cambios_datos:
                        cursor.execute("""
                            UPDATE personas
                            SET nombre = %s,
                                apellido = %s,
                                fecha_nac = %s,
                                genero = %s
                            WHERE id = %s
                        """, (
                            participante2_form["nombre"],
                            participante2_form["apellido"],
                            participante2_form["fecha_nac"],
                            participante2_form["genero"],
                            persona2_id,
                        ))
                else:
                    cursor.execute("""
                        INSERT INTO personas
                            (dni, nombre, apellido, fecha_nac, genero)
                        VALUES (%s, %s, %s, %s, %s)
                    """, (
                        participante2_form["dni"],
                        participante2_form["nombre"],
                        participante2_form["apellido"],
                        participante2_form["fecha_nac"],
                        participante2_form["genero"],
                    ))
                    persona2_id = cursor.lastrowid

                cursor.execute("""
                    SELECT id
                    FROM inscripcion_participantes
                    WHERE inscripcion_id = %s AND orden = 2
                    FOR UPDATE
                """, (inscripcion_id,))
                participante2_fila = cursor.fetchone()
                if participante2_fila:
                    cursor.execute("""
                        UPDATE inscripcion_participantes
                        SET persona_id = %s, talle_remera = %s
                        WHERE id = %s
                    """, (
                        persona2_id,
                        participante2_form["talle_remera"],
                        participante2_fila["id"],
                    ))
                else:
                    cursor.execute("""
                        INSERT INTO inscripcion_participantes
                            (inscripcion_id, persona_id, orden, talle_remera)
                        VALUES (%s, %s, 2, %s)
                    """, (
                        inscripcion_id,
                        persona2_id,
                        participante2_form["talle_remera"],
                    ))

            for orden, talle_participante in talles_adicionales:
                if orden == 2 and requiere_segundo:
                    continue
                guardar_talle_participante(
                    cursor, inscripcion_id, orden, talle_participante
                )

            # -------------------------
            # VALIDAR DORSAL REPETIDO
            # -------------------------
            if dorsal:
                cursor.execute("""
                    SELECT numero_inscripcion
                    FROM inscripciones
                    WHERE evento_id = %s
                    AND dorsal = %s
                    AND numero_inscripcion <> %s
                    FOR UPDATE
                """, (evento_id, dorsal, numero))

                existe = cursor.fetchone()



                if existe:
                    conn.rollback()
                    cursor.close()
                    conn.close()
                    return f"""
                    <script>
                    alert("El dorsal {dorsal} ya está asignado en este evento.");
                    history.back();
                    </script>
                    """

            cursor.execute("""
            UPDATE inscripciones
            SET dorsal=%s,
                distancia_id=%s,
                talle_remera=%s
            WHERE numero_inscripcion=%s
            """, (dorsal, distancia_id, talle, numero))

            cursor.execute("""
                UPDATE inscripcion_participantes
                SET talle_remera = %s
                WHERE inscripcion_id = %s AND orden = 1
            """, (talle, inscripcion_id))

            # ---------------------------------
            # SI CAMBIÓ DISTANCIA
            # ---------------------------------

            if str(distancia_anterior) != str(distancia_id):

                # solo si está pendiente
                if estado_pago == "pendiente":

                    # traer nuevo precio
                    cursor.execute("""
                    SELECT precio
                    FROM distancias
                    WHERE id = %s
                    """, (distancia_id,))

                    nueva_distancia = cursor.fetchone()

                    nuevo_precio = nueva_distancia["precio"]

                    # actualizar pago pendiente
                    cursor.execute("""
                    UPDATE pagos
                    SET monto = %s
                    WHERE inscripcion_id = %s
                    AND estado = 'pendiente'
                    """, (
                        nuevo_precio,
                        inscripcion_id
                    ))

            # -------------------------
            # RECARGAR CAMPOS EXTRA
            # -------------------------

            cursor.execute("""
            SELECT *
            FROM distancia_campos
            WHERE distancia_id = %s
            ORDER BY id
            """, (distancia_id,))

            campos_extra = cursor.fetchall()

            # -------------------------
            # GUARDAR CAMPOS EXTRA
            # -------------------------

            cursor.execute("""
            DELETE FROM inscripcion_respuestas
            WHERE inscripcion_id = %s
            """, (inscripcion_id,))

            for campo in campos_extra:


                valor = request.form.get(f"campo_{campo['id']}", "")



                cursor.execute("""
                INSERT INTO inscripcion_respuestas
                (inscripcion_id, campo_id, valor)
                VALUES (%s,%s,%s)
                """, (
                    inscripcion_id,
                    campo["id"],
                    valor
                ))

            # Al convertir una posta a individual, eliminar solo la relación del
            # participante 2. La persona permanece intacta en personas y el
            # participante 1, la inscripción y sus pagos no se alteran. Esto se
            # ejecuta dentro de la transacción y después de las validaciones.
            if not requiere_segundo and any(
                participante.get("orden") == 2
                for participante in participantes_inscripcion
            ):
                cursor.execute("""
                    DELETE FROM inscripcion_participantes
                    WHERE inscripcion_id = %s AND orden = 2
                """, (inscripcion_id,))

            conn.commit()

            tab = request.args.get("tab") or request.form.get("tab") or "resumen"
            cerrar_recursos_edicion()

            return redirect(f"/inscripcion/{numero}?ok=1&tab={tab}")

        # -------------------------

        except Exception:
            import logging
            logging.exception("Error al guardar la inscripción %s", numero)
            try:
                conn.rollback()
            except Exception:
                logging.exception("No se pudo revertir la edición de la inscripción %s", numero)
            cerrar_recursos_edicion()
            return "<h2>No se pudieron guardar los cambios. Intentá nuevamente; si el problema continúa, contactá al administrador.</h2>"
    # CARGAR DATOS INSCRIPCION
    # -------------------------
    cursor.execute("""
    SELECT
        i.id,
        i.numero_inscripcion,
        i.fecha_inscripcion,
        i.estado_pago,
        i.dorsal,
        i.distancia_id,
        i.talle_remera,
        c.nombre AS categoria,
        i.evento_id,           

        p.nombre,
        p.apellido,
        p.dni,
        p.email,
        p.celular,
        p.ciudad,
        p.fecha_nac,
        p.instagram,
        p.facebook,
        p.strava,
        p.genero,
        p.team_id,

        t.nombre AS team,
        d.nombre AS distancia

    FROM inscripciones i
    JOIN personas p ON p.id = i.persona_id
    JOIN distancias d ON d.id = i.distancia_id
    LEFT JOIN categorias c ON c.id = i.categoria_id
    LEFT JOIN teams t ON p.team_id = t.id
    WHERE i.numero_inscripcion=%s
    """, (numero,))
    ins = cursor.fetchone()
    evento_id = ins["evento_id"]


    inscripcion_id = ins["id"]
    evento_edad = datos_edad_evento(cursor, evento_id)

    # -------------------------
    # PARTICIPANTES INSCRIPCIÓN
    # -------------------------

    cursor.execute("""
    SELECT
        ip.orden,
        ip.persona_id,
        ip.talle_remera,
        p.nombre,
        p.apellido,
        p.dni,
        p.fecha_nac,
        p.genero
    FROM inscripcion_participantes ip
    JOIN personas p ON p.id = ip.persona_id
    WHERE ip.inscripcion_id = %s
    ORDER BY ip.orden
    """, (inscripcion_id,))

    participantes_inscripcion = cursor.fetchall()

    participante_principal = next(
        (p for p in participantes_inscripcion if p.get("orden") == 1), None
    )
    talle_principal_actual = normalizar_talle(
        (participante_principal or {}).get("talle_remera")
    ) or normalizar_talle(ins.get("talle_remera"))

    if ins and ins.get("fecha_nac"):
        ins["fecha_nac"] = ins["fecha_nac"].strftime("%Y-%m-%d")

    cursor.execute("""
    SELECT id, nombre, participantes_por_inscripcion, incluye_remera, activo
    FROM distancias
    WHERE evento_id = %s
    AND (activo = 1 OR id = %s)
    ORDER BY nombre
    """, (evento_id, ins["distancia_id"]))

    distancias = cursor.fetchall()
    distancia_actual_seleccionada = next(
        (d for d in distancias if d["id"] == ins["distancia_id"]), {}
    )
    participantes_adicionales_form = [
        p for p in participantes_inscripcion if p.get("orden", 1) > 1
    ]
    tiene_segundo_registrado = any(
        p.get("orden") == 2 for p in participantes_adicionales_form
    )
    hay_modalidad_dos = any(
        int(d.get("participantes_por_inscripcion") or 1) >= 2
        for d in distancias
    )
    if hay_modalidad_dos and not tiene_segundo_registrado:
        participantes_adicionales_form.insert(0, {
            "orden": 2,
            "persona_id": "",
            "nombre": "",
            "apellido": "",
            "dni": "",
            "genero": "",
            "fecha_nac": None,
            "talle_remera": None,
        })

    # -------------------------
    # CAMPOS EXTRA DISTANCIA
    # -------------------------

    cursor.execute("""
    SELECT *
    FROM distancia_campos
    WHERE distancia_id = %s
    ORDER BY id
    """, (ins["distancia_id"],))

    campos_extra = cursor.fetchall()

    # respuestas guardadas
    cursor.execute("""
    SELECT campo_id, valor
    FROM inscripcion_respuestas
    WHERE inscripcion_id = %s
    """, (inscripcion_id,))

    respuestas_db = cursor.fetchall()

    respuestas_extra = {}

    for r in respuestas_db:
        respuestas_extra[r["campo_id"]] = r["valor"]

    # =========================
    # PAGOS DE LA INSCRIPCION
    # =========================
    cursor.execute("""
    SELECT
        id,
        monto,
        metodo,
        estado,
        referencia_externa,
        fecha_creacion,
        fecha_confirmacion
    FROM pagos
    WHERE inscripcion_id = %s
    ORDER BY fecha_creacion DESC
    """, (inscripcion_id,))

    pagos = cursor.fetchall()

    # -------------------------
    # CARGAR TEAMS
    # -------------------------

    cursor.execute("SELECT id,nombre FROM teams ORDER BY nombre")
    teams = cursor.fetchall()

    if not ins:
        cursor.close()
        conn.close()
        return layout("<h2>Inscripción no encontrada</h2>")



    # -------------------------
    # CONSTRUIR LISTA TEAMS
    # -------------------------
    lista_teams = ""

    for t in teams:
        lista_teams += f'<option value="{t["nombre"]}" data-id="{t["id"]}">'

    # -------------------------
    # HTML
    # -------------------------

    salida += f"""
    <script>

    function mostrar(seccion){{
        let resumen = document.getElementById("resumen")
        let corredor = document.getElementById("corredor")
        let pago = document.getElementById("pago")

        let secciones = {{
            resumen: resumen,
            corredor: corredor,
            pago: pago
        }}

        for (let key in secciones){{
            if(secciones[key]){{
                secciones[key].style.display = "none"
            }}
        }}

        if(secciones[seccion]){{
            secciones[seccion].style.display = "block"
        }}

        let input = document.getElementById("tab_actual")
        if(input){{
            input.value = seccion
        }}
    }}

    window.addEventListener("load", function(){{
        mostrar("{tab}")
    }})

    </script>
    """

    salida += mensaje

    salida += f"""
    <div style="margin-bottom:20px">

    <button type="button" onclick="mostrar('resumen')">Resumen</button>

    <button type="button" onclick="mostrar('corredor')">
    Datos del corredor
    </button>

    <button type="button" onclick="mostrar('pago')">
    Pagos
    </button>

    </div>
    """

    salida += f"""
    <form method="POST">

    <input type="hidden" name="tab" id="tab_actual" value="{tab}">

    <div id="resumen" style="display:none">

    <a href="/evento/{evento_id}/inscriptos" style="
    display:inline-block;
    margin-bottom:15px;
    padding:8px 15px;
    background:#4caf50;
    color:white;
    border-radius:6px;
    text-decoration:none;
    ">
    ← Volver a inscriptos
    </a>

    <h2>Resumen</h2>

    Código: {ins['numero_inscripcion']}<br><br>
    Categoría: {ins.get('categoria') or '-'}<br><br>

    Dorsal<br>
    <input
        type="number"
        name="dorsal"
        value="{ins['dorsal'] if ins['dorsal'] else ''}"
        style="width:120px;padding:6px"
    ><br><br>

    Distancia<br>
    <select name="distancia_id" style="width:220px;padding:6px;font-size:14px">
    """

    for d in distancias:

        selected = ""

        if d["id"] == ins["distancia_id"]:
            selected = "selected"

        nombre_distancia = d["nombre"]
        if not d.get("activo"):
            nombre_distancia += " (inactiva, modalidad actual)"

        salida += f"""
        <option value="{d['id']}"
            data-participantes="{d.get('participantes_por_inscripcion') or 1}"
            data-incluye-remera="{1 if d.get('incluye_remera') else 0}"
            {selected}>
        {nombre_distancia}
        </option>
        """
    salida += """
    </select>

    """
    salida += """
        <br><br>

        <button type="submit"
            style="
                background:#4CAF50;
                color:white;
                padding:12px 25px;
                border:none;
                border-radius:5px;
                font-size:16px;
                cursor:pointer;
            ">
            Guardar cambios
        </button>


    """
    # -------------------------
    # LISTA DE PARTICIPANTES
    # -------------------------

    html_participantes = ""

    if participantes_inscripcion:

        html_participantes += """
        <hr>
        <h3>Participantes de la inscripción</h3>
        """

        for participante in participantes_inscripcion:

            fecha_participante = participante.get("fecha_nac")

            if fecha_participante:
                try:
                    fecha_participante = fecha_participante.strftime("%d/%m/%Y")
                except:
                    pass

            html_participantes += f"""
            <div style="
                border:1px solid #ccc;
                padding:15px;
                margin-bottom:10px;
                border-radius:6px;
                background:#f8f9fa;
            ">

                <h4 style="margin-top:0">
                    Participante {participante['orden']}
                </h4>

                <b>Nombre:</b>
                {participante['nombre']} {participante['apellido']}<br>

                <b>DNI:</b>
                {participante['dni']}<br>

                <b>Género:</b>
                {participante.get('genero') or '-'}<br>

                <b>Fecha nacimiento:</b>
                {fecha_participante or '-'}<br>

                <b>Edad:</b>
                {edad_inscripcion(participante.get('fecha_nac'), evento_edad, ins, participante['orden'] == 1) if participante.get('fecha_nac') else '-'}
                ({CRITERIOS.get(evento_edad['criterio'], '-')})<br>

                <b>Talle remera:</b>
                {participante.get('talle_remera') or '-'}
            </div>
            """

    # 🔥 TODO ESTO JUNTO
    salida += f"""
    </select><br><br>
    <div style="margin:10px 0;font-size:18px;">
        <b>Talle remera:</b>
        <span style="color:#0d6efd;font-size:22px;font-weight:bold;">
            {ins["talle_remera"] or "-"}
        </span>
    </div>

    Fecha inscripción: {ins['fecha_inscripcion']}<br>
    Estado pago: {ins['estado_pago']}<br>
    Team: {ins.get('team','-')}<br>

    {html_participantes}


    </div>

    <hr>
    """

    # ------------------- CORREDOR -------------------
    salida += f"""
    <div id="corredor" style="display:none">

    <h2>Datos del corredor</h2>

    <div style="
        display:flex;
        gap:15px;
        align-items:flex-end;
        flex-wrap:wrap;
        margin-bottom:20px;
    ">

        <div>
            Nombre<br>
            <input
                type="text"
                name="nombre"
                value="{ins['nombre']}"
                style="width:180px"
            >
        </div>

        <div>
            Apellido<br>
            <input
                type="text"
                name="apellido"
                value="{ins['apellido']}"
                style="width:180px"
            >
        </div>

        <div>
            Sexo<br>
            <select name="genero" style="width:140px">
                <option value="">Seleccione...</option>
                <option value="M" {"selected" if ins.get("genero")=="M" else ""}>Masculino</option>
                <option value="F" {"selected" if ins.get("genero")=="F" else ""}>Femenino</option>
                <option value="X" {"selected" if ins.get("genero")=="X" else ""}>Otro</option>
            </select>
        </div>

        <div>
            Edad<br>
            <input
                type="text"
                id="edad"
                value="{edad_inscripcion(ins.get('fecha_nac'), evento_edad, ins) if ins.get('fecha_nac') else ''}"
                readonly
                style="background:#eee;width:70px"
            >
        </div>

    </div>

    <div style="
        display:flex;
        gap:15px;
        align-items:flex-end;
        flex-wrap:wrap;
        margin-bottom:20px;
    ">

        <div>
            DNI<br>
            <input
                type="text"
                name="dni"
                value="{ins['dni']}"
                style="width:140px"
            >
        </div>

        <div>
            Fecha nacimiento<br>
            <input
                type="date"
                name="fecha_nac"
                value="{ins.get('fecha_nac','')}"
            >
        </div>

        <div>
            Email<br>
            <input
                type="email"
                name="email"
                value="{ins['email']}"
                style="width:230px"
            >
        </div>

        <div>
            Celular<br>
            <input
                type="text"
                name="celular"
                value="{ins.get('celular','')}"
                style="width:150px"
            >
        </div>

        <div>
            Ciudad<br>
            <input
                type="text"
                name="ciudad"
                value="{ins.get('ciudad','')}"
                style="width:180px"
            >
        </div>

    </div>
    Instagram<br>
    <input type="text" name="instagram" value="{ins.get('instagram','')}"><br><br>

    Facebook<br>
    <input type="text" name="facebook" value="{ins.get('facebook','')}"><br><br>

    Strava<br>
    <input type="text" name="strava" value="{ins.get('strava','')}"><br><br>
    """
    # -------------------------
    # CAMPOS EXTRA VISUALES
    # -------------------------

    salida += "<h3>Campos extra</h3>"

    for campo in campos_extra:

        valor = respuestas_extra.get(campo["id"], "")

        salida += f"<label>{campo['nombre']}</label><br>"

        # TEXTO
        if campo["tipo"] == "texto":

            salida += f"""
            <input
                type="text"
                name="campo_{campo['id']}"
                value="{valor}"
                style="width:300px"
            ><br><br>
            """

        # SELECT
        elif campo["tipo"] == "select":


            salida += f"""

            <select name="campo_{campo['id']}">
            """

            opciones = campo.get("opciones") or ""

            for op in opciones.split(","):

                op = op.strip()

                selected = "selected" if op == valor else ""

                salida += f"""
                <option value="{op}" {selected}>
                    {op}
                </option>
                """

            salida += "</select><br><br>"


    cursor.execute("""
    SELECT talle FROM stock_remeras
    WHERE evento_id = %s AND activo = 1
    ORDER BY talle
    """, (ins["evento_id"],))
    talles = cursor.fetchall()
    talles_visibles = {normalizar_talle(t["talle"]): t["talle"] for t in talles}
    talles_historicos = {
        normalizar_talle(p.get("talle_remera")): p.get("talle_remera")
        for p in participantes_inscripcion if normalizar_talle(p.get("talle_remera"))
    }
    if talle_principal_actual and talle_principal_actual not in talles_visibles:
        talles_historicos.setdefault(talle_principal_actual, talle_principal_actual)
    salida += "Talle remera<br>"
    salida += '<select name="talle_remera">'
    salida += '<option value="">Seleccionar</option>'
    for talle_opcion in sorted(talles_visibles.values(), key=str.upper):
        selected = "selected" if talle_principal_actual == normalizar_talle(talle_opcion) else ""
        salida += f"<option value='{talle_opcion}' {selected}>{talle_opcion}</option>"
    for talle_opcion in sorted(talles_historicos.values(), key=str.upper):
        if normalizar_talle(talle_opcion) in talles_visibles:
            continue
        selected = "selected" if talle_principal_actual == normalizar_talle(talle_opcion) else ""
        salida += f"<option value='{talle_opcion}' {selected}>{talle_opcion} (histórico)</option>"

    salida += '</select><br><br>'

    # 👇 ACÁ ABRÍ DE NUEVO
    salida += f"""
    Team / Equipo<br>

    <input type="text" name="team_input" id="team_input"
    placeholder="Escribir equipo..."
    value="{'' if not ins.get('team') or ins.get('team').strip().lower() in ['none',''] else ins.get('team')}">

    <input type="hidden" name="team_id" id="team_id"
    value="{ins.get('team_id') if ins.get('team_id') else ''}">

    <div id="lista_teams" style="border:1px solid #ccc;max-height:120px;overflow:auto"></div>

    """
    # -------------------------
    # PARTICIPANTES DE LA INSCRIPCIÓN
    # -------------------------

    if participantes_adicionales_form:

        salida += f"""
        <div id="participantes-adicionales"
             data-hay-segundo="{1 if tiene_segundo_registrado else 0}">
        <hr>

        <h2>Participantes adicionales de la inscripción</h2>
        """

        # Arrancamos desde el segundo participante.
        # El primero ya aparece arriba como "Datos del corredor".
        for participante in participantes_adicionales_form:

            fecha_nac_obj = participante.get("fecha_nac")
            edad = ""

            if fecha_nac_obj:

                edad = edad_inscripcion(fecha_nac_obj, evento_edad, ins, participante["orden"] == 1)

                fecha_nac = fecha_nac_obj.strftime("%Y-%m-%d")
            else:
                fecha_nac = ""

            talle_actual_participante = normalizar_talle(participante.get("talle_remera"))
            salida += f"""
            <div style="
                border:1px solid #ccc;
                border-radius:8px;
                padding:15px;
                margin-bottom:15px;
            ">

                <h3>Participante {participante['orden']}</h3>

                <input type="hidden"
                    name="participante_id_{participante['orden']}"
                    value="{participante.get('persona_id', '')}">

                <div style="
                    display:flex;
                    gap:15px;
                    flex-wrap:wrap;
                    align-items:flex-end;
                ">

                    <div>
                        Nombre<br>
                <input type="text"
                    {"data-segundo-campo='1'" if participante['orden'] == 2 else ''}
                            name="participante_nombre_{participante['orden']}"
                            value="{participante.get('nombre', '')}">
                    </div>

                    <div>
                        Apellido<br>
                <input type="text"
                    {"data-segundo-campo='1'" if participante['orden'] == 2 else ''}
                            name="participante_apellido_{participante['orden']}"
                            value="{participante.get('apellido', '')}">
                    </div>

                    <div>
                        DNI<br>
                <input type="text"
                    {"data-segundo-campo='1'" if participante['orden'] == 2 else ''}
                            name="participante_dni_{participante['orden']}"
                            value="{participante.get('dni', '')}">
                    </div>

                    <div>
                        Género<br>
                        <select {"data-segundo-campo='1'" if participante['orden'] == 2 else ''} name="participante_genero_{participante['orden']}">

                            <option value="">Seleccionar</option>

                            <option value="M"
                            {"selected" if participante.get("genero") == "M" else ""}>
                            Masculino
                            </option>

                            <option value="F"
                            {"selected" if participante.get("genero") == "F" else ""}>
                            Femenino
                            </option>

                        </select>
                    </div>

                    <div>
                        Fecha nacimiento<br>
                        <input type="date"
                            {"data-segundo-campo='1'" if participante['orden'] == 2 else ''}
                            name="participante_fecha_nac_{participante['orden']}"
                            value="{fecha_nac}">
                    </div>

                    <div>
                        Edad<br>
                        <input type="number"
                            name="participante_edad_{participante['orden']}"
                            value="{edad}"
                            style="width:70px;">
                    </div>

                <div>
                    Talle remera<br>

                    <select {"data-segundo-campo='1'" if participante['orden'] == 2 else ''}
                            {"data-segundo-talle='1'" if participante['orden'] == 2 else ''}
                            name="participante_talle_remera_{participante['orden']}">

                        <option value="">Seleccionar</option>

                        {''.join(f'<option value="{op}" {"selected" if talle_actual_participante == normalizar_talle(op) else ""}>{op}</option>' for op in sorted(talles_visibles.values(), key=str.upper))}
                        {f'<option value="{talle_actual_participante}" selected>{talle_actual_participante} (histórico)</option>' if talle_actual_participante and talle_actual_participante not in talles_visibles else ''}
                    </select>
                </div>    

                    </div>

                </div>


            """

        salida += "</div>"

    else:
        salida += '<div id="participantes-adicionales" data-hay-segundo="0" style="display:none"></div>'

    salida += """
    <script>
    (function() {
        const distancia = document.querySelector('select[name="distancia_id"]');
        const bloque = document.getElementById("participantes-adicionales");
        if (!distancia || !bloque) return;

        function actualizarParticipanteDos() {
            const opcion = distancia.options[distancia.selectedIndex];
            const cantidad = parseInt(opcion?.dataset.participantes || "1", 10);
            const incluyeRemera = opcion?.dataset.incluyeRemera === "1";
            const requiereDos = cantidad >= 2;
            const tieneFila = bloque.dataset.haySegundo === "1";

            bloque.style.display = requiereDos || tieneFila ? "block" : "none";
            bloque.querySelectorAll("[data-segundo-campo]").forEach(campo => {
                const esTalle = campo.hasAttribute("data-segundo-talle");
                campo.disabled = !requiereDos || (esTalle && !incluyeRemera);
                campo.required = requiereDos && (!esTalle || incluyeRemera);
            });
        }

        distancia.addEventListener("change", actualizarParticipanteDos);
        actualizarParticipanteDos();
    })();
    </script>
    """

    salida += """
        <div style="margin-top:20px; margin-bottom:20px;">
            <button type="submit"
                style="
                    background:#4CAF50;
                    color:white;
                    padding:12px 25px;
                    border:none;
                    border-radius:5px;
                    font-size:16px;
                    cursor:pointer;
                ">
                Guardar cambios
            </button>
        </div>
    """

    salida += """
    </div>
    """



    # ------------------- PAGOS -------------------
    salida += f"""
    <hr>

    <div id="pago" style="display:none">

    <h2>Pagos</h2>

    <a href="/inscripcion/{numero}/marcar_pagado"
    style="
    display:inline-block;
    padding:10px;
    background:#4caf50;
    color:white;
    border-radius:5px;
    text-decoration:none;
    ">
    💰 Marcar como pagado
    </a>

    <a href="/inscripcion/{numero}/pago"
    style="
    display:inline-block;
    padding:8px 12px;
    background:#1976d2;
    color:white;
    border-radius:6px;
    text-decoration:none;
    font-size:14px;
    ">
    Registrar pago manual
    </a>

    <br><br>

    <table border="1" cellpadding="6" style="border-collapse:collapse;width:100%">

    <tr style="background:#eee">
    <th>ID</th>
    <th>Monto</th>
    <th>Método</th>
    <th>Estado</th>
    <th>Referencia</th>
    <th>Creado</th>
    <th>Confirmado</th>
    <th>Editar</th>
    </tr>
    """

    # 🔥 FILAS
    if not pagos:
        salida += "<tr><td colspan='8'>Sin pagos registrados</td></tr>"
    else:
        for p in pagos:

            estado_clase = ""
            estado_texto = p['estado']

            if p['estado'] in ["aprobado", "pagado"]:
                estado_texto = "Confirmado"
                estado_clase = "background:#4caf50;color:white;padding:3px 6px;border-radius:4px"
            elif p['estado'] == "pendiente":
                estado_texto = "Pendiente"
                estado_clase = "background:#ff9800;color:white;padding:3px 6px;border-radius:4px"
            elif p['estado'] == "bonificado":
                estado_texto = "🎁 Bonificado"
                estado_clase = "background:#2196F3;color:white;padding:3px 6px;border-radius:4px"    

            f_creacion = p['fecha_creacion'].strftime("%d/%m/%Y %H:%M") if p['fecha_creacion'] else "-"
            f_confirma = p['fecha_confirmacion'].strftime("%d/%m/%Y %H:%M") if p['fecha_confirmacion'] else "-"

            if p["metodo"] == "mercadopago":
                boton = "<span style='color:#888'>🔒</span>"
            else:
                boton = f"""
                <a href="/pago/{p['id']}/editar">
                    <button type="button">Editar</button>
                </a>
                """

            salida += f"""
            <tr>
                <td>{p['id']}</td>
                <td>${p['monto']}</td>
                <td>{p['metodo'] or 'Manual'}</td>
                <td><span style="{estado_clase}">{estado_texto}</span></td>
                <td>{p['referencia_externa'] or '-'}</td>
                <td>{f_creacion}</td>
                <td>{f_confirma}</td>
                <td>{boton}</td>
            </tr>
            """    

    salida += """
    </table>
    </div>

    <br><br>


    </form>
    """

    salida += """
    <script>

    function calcularEdad(){
        const entrada = document.querySelector("input[name='fecha_nac']");
        const salida = document.getElementById("edad");
        if (!entrada || !salida || !entrada.value) return;
        const [y,m,d] = entrada.value.split("-").map(Number);
        const criterio = "__CRITERIO_EDAD__";
        const referencia = "__REFERENCIA_EDAD__";
        let [ry,rm,rd] = referencia.split("-").map(Number);
        let edad = ry-y;
        if (criterio !== "anio_calendario" && (rm<m || (rm===m && rd<d))) edad--;
        salida.value = edad;
    }

    // CLAVE: esperar un poquito
    setTimeout(calcularEdad, 200)

    // también al cambiar
    document.addEventListener("input", function(e){
        if(e.target.name === "fecha_nac"){
            calcularEdad()
        }
    })

    </script>
    """.replace("__CRITERIO_EDAD__", evento_edad["criterio"]).replace(
        "__REFERENCIA_EDAD__", str(evento_edad["fecha_evento"] if evento_edad["criterio"] != INSCRIPCION
                                  else ins["fecha_inscripcion"] or date.today())[:10])


    salida += "<script>const teams = ["

    for t in teams:
        salida += f'{{ id: {t["id"]}, nombre: "{t["nombre"]}" }},'

    salida += "];</script>"



    salida += """
    <script>

    const input = document.getElementById("team_input");
    const hidden = document.getElementById("team_id");
    const lista = document.getElementById("lista_teams");

    if(input){
        input.addEventListener("keyup", function(){
            let texto = input.value.toLowerCase().trim();
            lista.innerHTML = "";
            hidden.value = "";

            if(texto.length === 0) return;

            let filtrados = teams.filter(t => 
                t.nombre.toLowerCase().includes(texto)
            );

            filtrados.forEach(t => {
                let div = document.createElement("div");
                div.innerText = t.nombre;

                div.onclick = function(){
                    input.value = t.nombre;
                    hidden.value = t.id;
                    lista.innerHTML = "";
                };

                lista.appendChild(div);
            });

            if(filtrados.length === 0){
                let nuevo = document.createElement("div");
                nuevo.innerText = "+ Crear equipo: " + input.value;

                nuevo.onclick = function(){
                    hidden.value = "";
                    lista.innerHTML = "";
                };

                lista.appendChild(nuevo);
            }
        });
    }

    </script>
    """


    cerrar_recursos_edicion()
    return layout(salida)


@organizador_bp.route("/test_pago")
def test_pago():
    
    return "FUNCIONA TEST"   

@organizador_bp.route("/inscripcion/<numero>/pago", methods=["GET","POST"])
def pantalla_pago(numero):
    
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
    SELECT i.id, i.evento_id, i.estado_pago, i.fecha_inscripcion,
           i.talle_remera, d.precio, d.nombre, d.incluye_remera,
           CASE
               WHEN i.estado_pago = 'pendiente'
                AND i.fecha_inscripcion < DATE_SUB(NOW(), INTERVAL 15 DAY)
               THEN 1 ELSE 0
           END AS reserva_vencida
    FROM inscripciones i
    JOIN distancias d ON d.id = i.distancia_id
    WHERE i.numero_inscripcion = %s
    """, (numero,))

    info = cursor.fetchone()
    

    if not info:
        return layout("<h2>Inscripción no encontrada</h2>")
    
    inscripcion_id = info["id"]

    
    if request.method == "POST":

        monto = request.form["monto"]
        estado = request.form["estado"]
        metodo = request.form["metodo"]
        
        cursor.execute("""
        SELECT id FROM pagos
        WHERE inscripcion_id = (
            SELECT id FROM inscripciones WHERE numero_inscripcion=%s
        )
        AND estado IN ('pagado','aprobado')
        """, (numero,))

        existe_pago = cursor.fetchone()

        if existe_pago:
            cursor.close()
            conn.close()
            return "<h2>⚠️ Esta inscripción ya tiene un pago Confirmado</h2>"
        if estado == "aprobado":
            estado = "pagado"

        reserva_valida = True
        if estado in ("pendiente", "pagado", "bonificado") and info["incluye_remera"]:
            talles = obtener_talles_inscripcion(cursor, inscripcion_id)
            reserva_valida, _motivo = validar_stock_talles(
                cursor,
                info["evento_id"],
                talles,
                excluir_inscripcion_id=inscripcion_id,
                permitir_inactivos=contar_seleccionados(talles),
            ) if talles else (False, "sin_configuracion")

        if estado == "pendiente" and not reserva_valida:
            conn.rollback()
            cursor.close()
            conn.close()
            return "<h2>No hay stock disponible para iniciar esta reserva pendiente.</h2>"

        cursor.execute("""
        INSERT INTO pagos (inscripcion_id, monto, metodo, estado, fecha_creacion)
        VALUES (%s,%s,%s,%s,NOW())
        """, (inscripcion_id, monto, metodo, estado))

        if reserva_valida:
            if estado == "pendiente" and (
                info["estado_pago"] == "vencido" or info["reserva_vencida"]
            ):
                cursor.execute("""
                    UPDATE inscripciones
                    SET estado_pago = %s, fecha_inscripcion = NOW()
                    WHERE id = %s
                """, (estado, inscripcion_id))
            else:
                cursor.execute("""
                    UPDATE inscripciones
                    SET estado_pago = %s
                    WHERE id = %s
                """, (estado, inscripcion_id))
        else:
            # El pago manual se registra, pero la inscripción no vuelve a
            # comprometer remeras sin stock; queda visible para revisión.
            cursor.execute("""
                UPDATE inscripciones
                SET estado_pago = 'vencido'
                WHERE id = %s
            """, (inscripcion_id,))
        conn.commit()

        cursor.close()
        conn.close()
        if not reserva_valida:
            return """
            <h2>Pago registrado.</h2>
            <p>No había stock suficiente para reservar las remeras. La inscripción quedó señalada para revisión manual.</p>
            """

        return redirect(f"/inscripcion/{numero}?ok=1&tab=pago")
    
    
    return layout(f"""
    <h2>Registrar pago</h2>

    Distancia: {info['nombre']}<br><br>

    <form method="POST">

    Monto<br>
    <input type="number" name="monto" value="{float(info['precio'])}"><br><br>

    Estado<br>

    <select name="estado">
    
        <option value="pendiente">PENDIENTE </option>
        <option value="pagado">PAGADO </option>
        <option value="bonificado">BONIFICADO </option>

    </select><br><br>

    Metodo<br>
    <select name="metodo">
        <option value="manual">Manual</option>
        <option value="efectivo">Efectivo</option>
        <option value="transferencia">Transferencia</option>
    </select><br><br>

    <button type="submit">Guardar</button>

    </form>
    """)
    
# =========================
# EDITAR PAGO
# =========================
@organizador_bp.route("/pago/<int:pago_id>/editar", methods=["GET","POST"])
def editar_pago(pago_id):

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # traer pago
    cursor.execute("""
    SELECT p.*, i.numero_inscripcion, i.id AS inscripcion_id,
           i.evento_id, i.estado_pago AS estado_inscripcion,
           i.fecha_inscripcion, i.talle_remera, d.incluye_remera,
           CASE
               WHEN i.estado_pago = 'pendiente'
                AND i.fecha_inscripcion < DATE_SUB(NOW(), INTERVAL 15 DAY)
               THEN 1 ELSE 0
           END AS reserva_vencida
    FROM pagos p
    JOIN inscripciones i ON i.id = p.inscripcion_id
    JOIN distancias d ON d.id = i.distancia_id
    WHERE p.id = %s
    """, (pago_id,))

    pago = cursor.fetchone()

    if not pago:
        return layout("<h2>Pago no encontrado</h2>")

    if request.method == "POST":

        monto = request.form["monto"]
        estado = request.form["estado"]
        metodo = request.form["metodo"]

        if estado == "aprobado":
            estado = "pagado"

        reserva_valida = True
        if estado in ("pendiente", "pagado", "bonificado") and pago["incluye_remera"]:
            talles = obtener_talles_inscripcion(cursor, pago["inscripcion_id"])
            reserva_valida, _motivo = validar_stock_talles(
                cursor,
                pago["evento_id"],
                talles,
                excluir_inscripcion_id=pago["inscripcion_id"],
                permitir_inactivos=contar_seleccionados(talles),
            ) if talles else (False, "sin_configuracion")

        if estado == "pendiente" and not reserva_valida:
            conn.rollback()
            cursor.close()
            conn.close()
            return "<h2>No hay stock disponible para reactivar esta reserva pendiente.</h2>"

        cursor.execute("""
        UPDATE pagos
        SET monto=%s, metodo=%s, estado=%s
        WHERE id=%s
        """, (monto, metodo, estado, pago_id))

        if reserva_valida:
            if estado == "pendiente" and (
                pago["estado_inscripcion"] == "vencido" or pago["reserva_vencida"]
            ):
                cursor.execute("""
                    UPDATE inscripciones
                    SET estado_pago = %s, fecha_inscripcion = NOW()
                    WHERE id = %s
                """, (estado, pago["inscripcion_id"]))
            else:
                cursor.execute("""
                    UPDATE inscripciones
                    SET estado_pago = %s
                    WHERE id = %s
                """, (estado, pago["inscripcion_id"]))
        else:
            cursor.execute("""
                UPDATE inscripciones
                SET estado_pago = 'vencido'
                WHERE id = %s
            """, (pago["inscripcion_id"],))

        conn.commit()
        cursor.close()
        conn.close()
        if not reserva_valida:
            return """
            <h2>Pago actualizado.</h2>
            <p>No había stock suficiente para reservar las remeras. La inscripción quedó señalada para revisión manual.</p>
            """
        return redirect(f"/inscripcion/{pago['numero_inscripcion']}?ok=1&tab=pago")

    return layout(f"""
    <h2>Editar pago #{pago['id']}</h2>

    <form method="POST">

    Monto<br>
    <input type="number" name="monto" value="{pago['monto']}"><br><br>

    Estado<br>
    <select name="estado">
        <option value="pendiente" {"selected" if pago['estado']=="pendiente" else ""}>Pendiente</option>
        <option value="pagado" {"selected" if pago['estado'] in ['pagado','aprobado'] else ""}>Pagado</option>
        <option value="bonificado"
        {"selected" if pago['estado']=="bonificado" else ""}>
        Bonificado
        </option>
    </select><br><br>

    Método<br>
    <select name="metodo">
        <option value="manual" {"selected" if pago['metodo']=="manual" else ""}>Manual</option>
        <option value="efectivo" {"selected" if pago['metodo']=="efectivo" else ""}>Efectivo</option>
        <option value="transferencia" {"selected" if pago['metodo']=="transferencia" else ""}>Transferencia</option>
    </select><br><br>

    <button type="submit">Guardar cambios</button>

    </form>
    """)
# -------------------------
# EDITAR EVENTO
# -------------------------

@organizador_bp.route("/evento/<int:evento_id>/editar", methods=["GET","POST"])
def editar_evento(evento_id):
    
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # =========================
    # POST (GUARDAR)
    # =========================
    if request.method == "POST":

        # 🔹 traer evento actual para conservar archivos existentes
        cursor.execute("SELECT * FROM eventos WHERE id=%s", (evento_id,))
        evento = cursor.fetchone()
        criterio = criterio_formulario(request.form.get("criterio_edad") or evento.get("criterio_edad") or INSCRIPCION)
        tiene_columna = columna_disponible(cursor)
        if criterio != INSCRIPCION and not tiene_columna:
            cursor.close()
            conn.close()
            return "Aplicá la migración de criterio de edad antes de guardar.", 400

        nombre = request.form["nombre"]
        fecha = request.form["fecha"]
        if advertencia_cambio(cursor, evento_id, evento, fecha, criterio) and not request.form.get("confirmar_edad"):
            cursor.close()
            conn.close()
            return "Confirmá el cambio de fecha o criterio en el formulario. " + AVISO_CAMBIO, 400
        hora_form = request.form.get("hora")
        hora = hora_form if hora_form else evento.get("hora")
        lugar = request.form["lugar"]
        provincia = request.form["provincia"]
        descripcion = request.form.get("descripcion", "")

        archivo_reglamento = request.files.get("reglamento_pdf")
        archivo_deslinde = request.files.get("deslinde_pdf")

        direccion = request.form.get("direccion")
        latitud = request.form.get("latitud")
        longitud = request.form.get("longitud")

        latitud = float(latitud) if latitud not in [None, "", "None"] else None
        longitud = float(longitud) if longitud not in [None, "", "None"] else None

        archivo = request.files.get("imagen")
        imagen = evento.get("imagen")

        # conservar valores actuales
        reglamento = evento.get("reglamento_archivo")
        deslinde = evento.get("deslinde_archivo")

        reglamento_activo = evento.get("reglamento_activo", 0)
        deslinde_activo = evento.get("deslinde_activo", 0)

        # -------------------------
        # DOCUMENTOS
        # -------------------------
        if archivo_reglamento and archivo_reglamento.filename:
            reglamento = guardar_archivo(archivo_reglamento, "documentos")
            reglamento_activo = 1

        if archivo_deslinde and archivo_deslinde.filename:
            deslinde = guardar_archivo(archivo_deslinde, "documentos")
            deslinde_activo = 1

        if archivo and archivo.filename:
            imagen = guardar_archivo(archivo, "eventos")

        # -------------------------
        # UPDATE
        # -------------------------
        cursor.execute("""
        UPDATE eventos
        SET nombre=%s,
            fecha=%s,
            hora=%s,
            lugar=%s,
            provincia=%s,
            descripcion=%s,
            direccion=%s,
            latitud=%s,
            longitud=%s,
            imagen=%s,
            reglamento_archivo=%s,
            reglamento_activo=%s,
            deslinde_archivo=%s,
            deslinde_activo=%s
        WHERE id=%s
        """, (
            nombre,
            fecha,
            hora,
            lugar,
            provincia,
            descripcion,
            direccion,
            latitud,
            longitud,
            imagen,
            reglamento,
            reglamento_activo,
            deslinde,
            deslinde_activo,
            evento_id
        ))
        if tiene_columna:
            cursor.execute("UPDATE eventos SET criterio_edad=%s WHERE id=%s", (criterio, evento_id))

        conn.commit()
        cursor.close()
        conn.close()
        return f"""
        <script>
        alert("Evento actualizado");
        window.location.href="/evento/{evento_id}/panel";
        </script>
        """

    # =========================
    # GET
    # =========================
    cursor.execute("SELECT * FROM eventos WHERE id=%s",(evento_id,))
    evento = cursor.fetchone()

    hora = evento.get("hora")

    if hora:
        try:
            hora = hora.strftime("%H:%M")
        except:
            hora = str(hora)[:5]
    else:
        hora = ""

    cursor.close()
    conn.close()

    salida = f"""
    <form method="POST" enctype="multipart/form-data">

    <h2>Editar evento</h2>

    Nombre del evento<br>
    <input type="text" name="nombre" value="{evento.get('nombre','')}" style="width:400px"><br><br>

    Fecha<br>
    <input type="date" name="fecha" value="{evento.get('fecha','')}"><br><br>
    {selector_criterio(evento.get("criterio_edad") or INSCRIPCION, "criterio_edad" in evento)}
    <p>{AVISO_CAMBIO}</p>
    {CONFIRMAR_CAMBIO}<br><br>

    Hora<br>
    <input type="time" name="hora" value="{str(hora)[:5] if hora else ''}"><br><br>

    Lugar<br>
    <input type="text" name="lugar" value="{evento.get('lugar','')}" style="width:400px"><br><br>

    Provincia<br>
    <input type="text" name="provincia" value="{evento.get('provincia','')}" style="width:400px"><br><br>

    <h3>Descripción</h3>
    <button type="button" onclick="document.getElementById('subirImgEditor').click()" style="
    padding:10px 16px;
    background:#1565c0;
    color:white;
    border:none;
    border-radius:6px;
    cursor:pointer;
    margin-bottom:10px;
    ">
    📷 Insertar imagen
    </button>

<input type="file" id="subirImgEditor" accept="image/*" style="display:none">
    <textarea id="editor" name="descripcion" style="width:100%;height:200px;">
    {evento.get("descripcion","")}
    </textarea><br><br>

    <h3>Ubicación del evento</h3>

    <input type="text"
        id="direccion"
        name="direccion"
        value="{evento.get('direccion','')}"
        style="width:330px">

    <button
        type="button"
        onclick="buscarDireccion()">
        🔍 
    </button>

    <br><br>

    <input type="hidden" id="latitud" name="latitud"
    value="{evento.get('latitud','')}">

    <input type="hidden" id="longitud" name="longitud"
    value="{evento.get('longitud','')}">

    <div style="max-width:400px;margin-top:10px">
        <div id="map" style="width:100%;height:180px;border-radius:10px"></div>
    </div>

    <br><br>

    <h3>Imagen</h3>

    <input type="file" name="imagen" accept="image/*" onchange="previewImagen(event)"><br><br>

    <img id="preview" style="max-width:200px;border-radius:8px;display:none">

    <img src="/evento_imagen/{evento.get('imagen') or 'logo.png'}"
    style="max-width:200px;border-radius:8px;"><br><br>

    <h3>Reglamento (PDF)</h3>
    <input type="file" name="reglamento_pdf" accept=".pdf"><br>
    Archivo actual: {evento.get('reglamento','Sin archivo')}<br><br>

    <h3>Deslinde (PDF)</h3>
    <input type="file" name="deslinde_pdf" accept=".pdf"><br>
    Archivo actual: {evento.get('deslinde','Sin archivo')}<br><br>

    <button type="submit" style="
    padding:10px 20px;
    background:#222;
    color:white;
    border:none;
    border-radius:6px;
    cursor:pointer;
    ">
    Guardar cambios
    </button>
    
    <script>
    document.querySelector("form").addEventListener("submit", function() {{
        for (var instance in CKEDITOR.instances) {{
            CKEDITOR.instances[instance].updateElement();
        }}
    }});
    </script>

    </form>
    """
    salida += """
    <script>
    function previewImagen(event){
        const input = event.target;
        const preview = document.getElementById("preview");

        if(input.files && input.files[0]){
            const reader = new FileReader();

            reader.onload = function(e){
                preview.src = e.target.result;
                preview.style.display = "block";
            }

            reader.readAsDataURL(input.files[0]);
        }
    }
    document.getElementById("subirImgEditor").addEventListener("change", async function () {

        const archivo = this.files[0];
        if (!archivo) return;

        const datos = new FormData();
        datos.append("upload", archivo);

        const resp = await fetch("/subir_imagen_simple", {
            method: "POST",
            body: datos
        });

        const json = await resp.json();

        if (json.url) {
            CKEDITOR.instances.editor.insertHtml(
                '<p><img src="' + json.url + '" style="max-width:100%;"></p>'
            );
        } else {
            alert("Error al subir imagen");
        }

        this.value = "";
    });
    </script>
    """
    # =========================
    # CKEDITOR
    # =========================
    salida += """
        <script src="https://cdn.ckeditor.com/4.22.1/full/ckeditor.js"></script>

        <script>
        CKEDITOR.replace('editor', {
        height: 350,
        uploadUrl: '/subir_imagen',
        filebrowserUploadUrl: '/subir_imagen',
        filebrowserUploadMethod: 'form',

        toolbar: [
            { name: 'styles', items: ['Format','Font','FontSize'] },
            { name: 'basicstyles', items: ['Bold','Italic','Underline','Strike'] },
            { name: 'colors', items: ['TextColor','BGColor'] },
            { name: 'paragraph', items: ['NumberedList','BulletedList','Outdent','Indent','Blockquote'] },
            { name: 'links', items: ['Link','Unlink'] },
            { name: 'insert', items: ['UploadImage','Image','Table','HorizontalRule'] },
            { name: 'clipboard', items: ['Undo','Redo'] },
            { name: 'tools', items: ['Maximize','Source'] }
        ],

        removeButtons: '',
        allowedContent: true
    });
    </script>
    """

    salida += """
    <link rel="stylesheet"
    href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>

    <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>

    
    """
        

    # =========================
    # MAPA
    # =========================

    salida += """
    <link rel="stylesheet"
    href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>

    <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
    """

    salida += f"""
    <script>

    let map;
    let marker;

    window.addEventListener("load", function() {{

        let lat = {evento.get("latitud") or -34.8};
        let lng = {evento.get("longitud") or -58.3};

        map = L.map("map").setView([lat, lng], 15);

        L.tileLayer(
            "https://tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png",
            {{
                maxZoom: 19,
                attribution: "© OpenStreetMap"
            }}
        ).addTo(map);

        marker = L.marker([lat, lng], {{
            draggable: true
        }}).addTo(map);

        // Arrastrar marcador
        marker.on("dragend", function() {{

            let p = marker.getLatLng();

            document.getElementById("latitud").value = p.lat;
            document.getElementById("longitud").value = p.lng;

        }});

        // Click sobre el mapa
        map.on("click", function(e) {{

            marker.setLatLng(e.latlng);

            document.getElementById("latitud").value = e.latlng.lat;
            document.getElementById("longitud").value = e.latlng.lng;

        }});

    }});


    // =========================
    // Buscar dirección
    // =========================

    async function buscarDireccion() {{

        let direccion = document.getElementById("direccion").value.trim();

        if (!direccion) return;

        let resp = await fetch(
            "https://nominatim.openstreetmap.org/search?format=json&limit=1&q=" +
            encodeURIComponent(direccion)
        );

        let datos = await resp.json();

        if (datos.length == 0) {{
            alert("Dirección no encontrada.");
            return;
        }}

        let lat = parseFloat(datos[0].lat);
        let lng = parseFloat(datos[0].lon);

        map.setView([lat, lng], 16);

        marker.setLatLng([lat, lng]);

        document.getElementById("latitud").value = lat;
        document.getElementById("longitud").value = lng;

    }}
    document
    .getElementById("direccion")
    .addEventListener("keydown", function(e){{

        if(e.key=="Enter"){{

            e.preventDefault();

            buscarDireccion();

        }}

    }});
    </script>
    """

    return layout(salida)

# ---------------------------------------------------
# SUBIR IMÁGENES DESDE EL EDITOR
# ---------------------------------------------------

@organizador_bp.route("/subir_imagen", methods=["POST"])
def subir_imagen():
    archivo = request.files.get("upload")
    if not archivo or not archivo.filename:
        return jsonify({"uploaded": False, "error": {"message": "No se pudo subir el archivo"}}), 400
    nombre = guardar_archivo(archivo, "mapas")
    url = url_archivo("mapas", nombre)
    if request.args.get("CKEditorFuncNum", type=int) is not None:
        func_num = request.args.get("CKEditorFuncNum", type=int)
        return f'<script>window.parent.CKEDITOR.tools.callFunction({func_num}, "{url}", "Imagen subida correctamente");</script>'
    return jsonify({"uploaded": True, "url": url})

@organizador_bp.route("/evento/<int:evento_id>/publicar")
def publicar_evento(evento_id):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("UPDATE eventos SET publicado = 1 WHERE id = %s", (evento_id,))
    conn.commit()

    cursor.close()
    conn.close()

    return redirect(f"/evento/{evento_id}/panel")

@organizador_bp.route("/evento/<int:evento_id>/ocultar")
def ocultar_evento(evento_id):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("UPDATE eventos SET publicado = 0 WHERE id = %s", (evento_id,))
    conn.commit()

    cursor.close()
    conn.close()

    return redirect(f"/evento/{evento_id}/panel")

@organizador_bp.route("/evento/<int:evento_id>/exportar")
def pantalla_exportar(evento_id):

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT id, nombre
        FROM distancias
        WHERE evento_id = %s
    """, (evento_id,))

    distancias = cursor.fetchall()

    cursor.close()
    conn.close()

    salida = f"""
    <h2>Exportar participantes</h2>

    <form method="GET" action="/evento/{evento_id}/exportar_excel">

    Estado:<br>
    <select name="estado">
        <option value="">Todos</option>
        <option value="pagado">Pagados</option>
        <option value="bonificado">Bonificados</option>
        <option value="pendiente">Pendientes</option>
        <option value="vencido">Vencidos</option>
    </select><br><br>

    Distancia:<br>
    <select name="distancia">
        <option value="">Todas</option>
    """

    for d in distancias:
        salida += f"<option value='{d['id']}'>{d['nombre']}</option>"

    salida += """
    </select><br><br>

    <button type="submit">
        Generar Excel
    </button>

    </form>
    """

    return layout(salida)
@organizador_bp.route("/subir_imagen_simple", methods=["POST"])
def subir_imagen_simple():
    archivo = request.files.get("upload")
    if not archivo or not archivo.filename:
        return jsonify({"error": "sin archivo"}), 400
    nombre = guardar_archivo(archivo, "mapas")
    return jsonify({"url": url_archivo("mapas", nombre)})

@organizador_bp.route("/evento/<int:evento_id>/cupones")
def pantalla_cupones(evento_id):

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT
            c.*,
            (
                SELECT COUNT(*)
                FROM inscripciones i
                WHERE i.cupon_id = c.id
                  AND {condicion_uso}
            ) AS usos
        FROM cupones c
        WHERE c.evento_id=%s
        ORDER BY c.clave
    """.format(condicion_uso=CONDICION_USO_CUPON), (evento_id,))

    cupones = cursor.fetchall()

    cursor.close()
    conn.close()

    salida = f"""

    <a href="/evento/{evento_id}/panel">
        <button style="margin-bottom:15px;">
            ⬅ Volver al panel
        </button>
    </a>

    <h2>🎟️ Cupones de descuento</h2>

    <a href="/evento/{evento_id}/nuevo_cupon">
        <button>➕ Nuevo cupón</button>
    </a>

    <br><br>

    <table border="1" cellpadding="8" style="border-collapse:collapse;width:100%">

    <tr style="background:#efefef">
        <th>Código</th>
        <th>Desc.</th>
        <th>Desde</th>
        <th>Hasta</th>
        <th>Usos</th>
        <th>Activo</th>
        <th>Acciones</th>
    </tr>
    """

    for c in cupones:

        if c["max_usos"]:
            usos = f"{c['usos']} / {c['max_usos']}"
        else:
            usos = f"{c['usos']} / ∞"

        salida += f"""
        <tr>

        <td>{c['clave']}</td>

        <td>{c['descuento']}%</td>

        <td>{c['fecha_desde']}</td>

        <td>{c['fecha_hasta']}</td>

        <td>{usos}</td>


        <td>{"🟢 Activo" if c["activo"] else "🔴 Inactivo"}</td>

        
        <td>

        <a href="/evento/{evento_id}/editar_cupon/{c['id']}">
        ✏️
        </a>

        &nbsp;

        <a href="/evento/{evento_id}/eliminar_cupon/{c['id']}"
        onclick="return confirm('¿Eliminar este cupón?')">

        🗑️

        </a>

        </td>

        </tr>
        """

    salida += "</table>"

    return layout(salida, evento_id=evento_id)
@organizador_bp.route("/evento/<int:evento_id>/nuevo_cupon")
def nuevo_cupon(evento_id):

    hoy = datetime.now().strftime("%Y-%m-%d")

    salida = f"""
    <h2>➕ Nuevo cupón</h2>

    <form method="POST" action="/evento/{evento_id}/guardar_cupon">

    Código<br>
    <input type="text" name="clave" required
           style="width:250px"><br><br>

    Descuento (%)<br>
    <input type="number" name="descuento"
           min="1" max="100"
           required><br><br>

    Fecha desde<br>
    <input type="date"
           name="fecha_desde"
           value="{hoy}"
           required><br><br>

    Fecha hasta<br>
    <input type="date"
           name="fecha_hasta"
           value="{hoy}"
           required><br><br>

    Máximo de usos<br>
    <input type="number"
           name="max_usos"
           placeholder="Vacío = ilimitado"><br><br>

    <label>
        <input type="checkbox"
               name="activo"
               checked>
        Activo
    </label>

    <br><br>

    <button type="submit">
        💾 Guardar cupón
    </button>

    </form>
    """

    return layout(salida, evento_id=evento_id)
@organizador_bp.route("/evento/<int:evento_id>/guardar_cupon", methods=["POST"])
def guardar_cupon(evento_id):

    clave = request.form["clave"].strip().upper()

    descuento = request.form["descuento"]

    fecha_desde = request.form["fecha_desde"]

    fecha_hasta = request.form["fecha_hasta"]

    max_usos = request.form.get("max_usos")

    activo = 1 if request.form.get("activo") else 0

    if max_usos == "":
        max_usos = None

    conn = get_db_connection()
    cursor = conn.cursor()

    # Verificar si ya existe el código para este evento
    cursor.execute("""
        SELECT id
        FROM cupones
        WHERE evento_id=%s
        AND UPPER(clave)=UPPER(%s)
    """, (evento_id, clave))

    if cursor.fetchone():

        cursor.close()
        conn.close()

        salida = f"""
        <h2>⚠ Cupón duplicado</h2>

        Ya existe un cupón con el código:

        <h3>{clave}</h3>

        <br>

        <a href="/evento/{evento_id}/nuevo_cupon">
            <button>Volver</button>
        </a>
        """

        return layout(salida, evento_id=evento_id)

    cursor.execute("""
        INSERT INTO cupones
        (
            evento_id,
            clave,
            descuento,
            fecha_desde,
            fecha_hasta,
            activo,
            max_usos,
            usos
        )
        VALUES
        (%s,%s,%s,%s,%s,%s,%s,0)
    """, (
        evento_id,
        clave,
        descuento,
        fecha_desde,
        fecha_hasta,
        activo,
        max_usos
    ))

    conn.commit()

    cursor.close()
    conn.close()

    return redirect(f"/evento/{evento_id}/cupones")
@organizador_bp.route("/evento/<int:evento_id>/editar_cupon/<int:cupon_id>")
def editar_cupon(evento_id, cupon_id):

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT *
        FROM cupones
        WHERE id=%s
    """,(cupon_id,))

    c = cursor.fetchone()

    cursor.close()
    conn.close()

    checked = "checked" if c["activo"] else ""

    max_usos = c["max_usos"] if c["max_usos"] else ""

    salida = f"""
    <h2>✏️ Editar cupón</h2>

    <form method="POST"
          action="/evento/{evento_id}/guardar_edicion_cupon/{cupon_id}">

    Código<br>
    <input type="text"
           name="clave"
           value="{c['clave']}"
           required><br><br>

    Descuento (%)<br>
    <input type="number"
           name="descuento"
           value="{c['descuento']}"
           min="1"
           max="100"
           required><br><br>

    Fecha desde<br>
    <input type="date"
           name="fecha_desde"
           value="{c['fecha_desde']}"><br><br>

    Fecha hasta<br>
    <input type="date"
           name="fecha_hasta"
           value="{c['fecha_hasta']}"><br><br>

    Máximo usos<br>
    <input type="number"
           name="max_usos"
           value="{max_usos}"><br><br>

    <label>
        <input type="checkbox"
               name="activo"
               {checked}>
        Activo
    </label>

    <br><br>

    <button>
        💾 Guardar cambios
    </button>

    </form>
    """

    return layout(salida, evento_id=evento_id)
@organizador_bp.route("/evento/<int:evento_id>/guardar_edicion_cupon/<int:cupon_id>", methods=["POST"])
def guardar_edicion_cupon(evento_id, cupon_id):

    clave = request.form["clave"].strip().upper()
    descuento = request.form["descuento"]
    fecha_desde = request.form["fecha_desde"]
    fecha_hasta = request.form["fecha_hasta"]

    max_usos = request.form.get("max_usos")
    if max_usos == "":
        max_usos = None

    activo = 1 if request.form.get("activo") else 0

    conn = get_db_connection()
    cursor = conn.cursor()

    # Verificar si ya existe otro cupón con el mismo código
    cursor.execute("""
        SELECT id
        FROM cupones
        WHERE evento_id=%s
        AND UPPER(clave)=UPPER(%s)
        AND id<>%s
    """, (evento_id, clave, cupon_id))

    if cursor.fetchone():

        cursor.close()
        conn.close()

        salida = f"""
        <h2>⚠ Cupón duplicado</h2>

        Ya existe otro cupón con el código:

        <h3>{clave}</h3>

        <br>

        <a href="/evento/{evento_id}/cupones">
            <button>Volver</button>
        </a>
        """

        return layout(salida, evento_id=evento_id)

    cursor.execute("""
        UPDATE cupones
        SET
            clave=%s,
            descuento=%s,
            fecha_desde=%s,
            fecha_hasta=%s,
            max_usos=%s,
            activo=%s
        WHERE id=%s
    """,(
        clave,
        descuento,
        fecha_desde,
        fecha_hasta,
        max_usos,
        activo,
        cupon_id
    ))

    conn.commit()

    cursor.close()
    conn.close()

    return redirect(f"/evento/{evento_id}/cupones")

@organizador_bp.route("/evento/<int:evento_id>/eliminar_cupon/<int:cupon_id>")
def eliminar_cupon(evento_id, cupon_id):

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        DELETE FROM cupones
        WHERE id=%s
    """,(cupon_id,))

    conn.commit()

    cursor.close()
    conn.close()

    return redirect(f"/evento/{evento_id}/cupones")
@organizador_bp.route("/evento/<int:evento_id>/exportar_excel")
def exportar_excel(evento_id):

    estado = request.args.get("estado")
    distancia = request.args.get("distancia")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # =========================
    # NOMBRE DEL EVENTO
    # =========================

    cursor.execute(
        "SELECT nombre FROM eventos WHERE id = %s",
        (evento_id,)
    )

    evento = cursor.fetchone()
    nombre_evento = evento["nombre"]

    # =========================
    # DATOS
    # =========================

    query = """
    SELECT
        i.id,
        ip.orden AS orden_participante,

        e.nombre AS evento,
        i.fecha_inscripcion, i.edad_evento,
        i.numero_inscripcion,

        p.nombre,
        p.apellido,
        p.dni,
        p.email,
        p.celular,
        p.fecha_nac,
        p.genero,

        c.nombre AS categoria,

        p.ciudad,
        p.direccion,

        pa.nombre AS pais,
        prov.nombre AS provincia,

        d.nombre AS distancia,

        i.estado_pago,

        d.participantes_por_inscripcion,

        pay.monto_total AS monto_pagado,
        pay.fecha_pago,

        i.fecha_inscripcion,
        i.dorsal,

        i.talle_remera,

        ip.talle_remera AS talle_remera_participante,

        t.nombre AS team

    FROM inscripciones i

    LEFT JOIN inscripcion_participantes ip
        ON ip.inscripcion_id = i.id

    JOIN personas p
        ON p.id = COALESCE(ip.persona_id, i.persona_id)

    JOIN distancias d
        ON d.id = i.distancia_id

    LEFT JOIN teams t
        ON t.id = p.team_id

    LEFT JOIN provincias prov
        ON prov.id = p.provincia_id

    LEFT JOIN paises pa
        ON pa.id = p.pais_id

    LEFT JOIN categorias c
        ON c.id = i.categoria_id

    LEFT JOIN (
        SELECT
            inscripcion_id,
            SUM(monto_unico) AS monto_total,
            MAX(fecha_pago_unica) AS fecha_pago
        FROM (
            SELECT
                inscripcion_id,
                COALESCE(NULLIF(referencia_externa, ''), CONCAT('pago:', id)) AS referencia_unica,
                MAX(monto) AS monto_unico,
                MAX(fecha_confirmacion) AS fecha_pago_unica
            FROM pagos
            WHERE estado IN ('pagado','aprobado')
            GROUP BY inscripcion_id,
                     COALESCE(NULLIF(referencia_externa, ''), CONCAT('pago:', id))
        ) pagos_unicos
        GROUP BY inscripcion_id
    ) pay
        ON pay.inscripcion_id = i.id

    JOIN eventos e
        ON e.id = i.evento_id

    WHERE i.evento_id = %s
    """

    params = [evento_id]

    # =========================
    # FILTRO ESTADO
    # =========================

    if estado:

        if estado == "pagado":

            query += """
                AND (
                    i.estado_pago IN ('pagado','aprobado')
                    OR EXISTS (
                        SELECT 1 FROM pagos pago_ok
                        WHERE pago_ok.inscripcion_id = i.id
                          AND pago_ok.estado IN ('aprobado','pagado')
                    )
                )
            """

        else:

            query += """
                AND i.estado_pago = %s
            """

            params.append(estado)

    # =========================
    # FILTRO DISTANCIA
    # =========================

    if distancia:

        query += """
            AND i.distancia_id = %s
        """

        params.append(distancia)

    evento_edad = datos_edad_evento(cursor, evento_id)
    cursor.execute(query, params)

    datos = cursor.fetchall()
    incluir_corredor_2 = any(
        int(d.get("participantes_por_inscripcion") or 1) >= 2
        for d in datos
    )

    # =========================
    # CAMPOS EXTRA
    # =========================

    cursor.execute("""
        SELECT
            dc.id,
            dc.nombre
        FROM distancia_campos dc

        JOIN distancias d
            ON d.id = dc.distancia_id

        WHERE d.evento_id = %s

        ORDER BY dc.id
    """, (evento_id,))

    campos_extra = cursor.fetchall()

    usar_campos_extra = len(campos_extra) > 0

    cursor.close()
    conn.close()

    # =========================
    # CREAR EXCEL
    # =========================

    wb = Workbook()

    ws = wb.active
    ws.title = "Participantes"

    # =========================
    # ENCABEZADOS
    # =========================

    headers = [

        "Evento",
        "Código",

        # CORREDOR 1
        "C1 Nombre",
        "C1 Apellido",
        "C1 DNI",
        "C1 Email",
        "C1 Celular",
        "C1 Fecha Nacimiento",
        "C1 Edad",
        "C1 Género",
        "C1 Categoría",
        "C1 Provincia",
        "C1 País",
        "C1 Ciudad",
        "C1 Dirección",
        "C1 Team",
        "C1 Talle Remera",

        # CORREDOR 2
        "C2 Nombre",
        "C2 Apellido",
        "C2 DNI",
        "C2 Email",
        "C2 Celular",
        "C2 Fecha Nacimiento",
        "C2 Edad",
        "C2 Género",
        "C2 Categoría",
        "C2 Provincia",
        "C2 País",
        "C2 Ciudad",
        "C2 Dirección",
        "C2 Team",
        "C2 Talle Remera",

        # DATOS DE LA INSCRIPCIÓN
        "Distancia",
        "Estado",
        "Monto Pagado",
        "Fecha Pago",
        "Fecha inscripción",
        "Dorsal"
    ]

    inicio_corredor_2 = headers.index("C2 Nombre")
    fin_corredor_2 = headers.index("Distancia")
    if not incluir_corredor_2:
        del headers[inicio_corredor_2:fin_corredor_2]

    for campo in campos_extra:
        headers.append(campo["nombre"])

    ws.append(headers)

    # =========================
    # EDAD
    # =========================

    from datetime import date

    def edad_exportada(fecha_nac, fila, principal=True):
        valor = edad_inscripcion(fecha_nac, evento_edad, fila, principal)
        return "" if valor is None else valor

    # =========================
    # CARGAR RESPUESTAS EXTRA
    # =========================

    respuestas_por_inscripcion = {}

    if usar_campos_extra:

        conn2 = get_db_connection()
        cursor2 = conn2.cursor(dictionary=True)

        cursor2.execute("""
            SELECT
                inscripcion_id,
                campo_id,
                valor
            FROM inscripcion_respuestas
        """)

        todas_respuestas = cursor2.fetchall()

        cursor2.close()
        conn2.close()

        for r in todas_respuestas:

            respuestas_por_inscripcion.setdefault(
                r["inscripcion_id"],
                {}
            )[r["campo_id"]] = r["valor"]

    # =========================
    # AGRUPAR POR INSCRIPCIÓN
    # =========================

    inscripciones = {}

    for d in datos:

        inscripcion_id = d["id"]

        if inscripcion_id not in inscripciones:

            inscripciones[inscripcion_id] = {
                "participante1": None,
                "participante2": None,
                "base": d
            }

        orden = d["orden_participante"]

        if orden == 1:

            inscripciones[inscripcion_id]["participante1"] = d

        elif orden == 2:

            inscripciones[inscripcion_id]["participante2"] = d

        else:

            # Inscripciones antiguas que no tienen
            # registro en inscripcion_participantes

            if inscripciones[inscripcion_id]["participante1"] is None:

                inscripciones[inscripcion_id]["participante1"] = d

    # =========================
    # ARMAR FILAS
    # =========================

    for inscripcion_id, info in inscripciones.items():

        d1 = info["participante1"]
        d2 = info["participante2"]

        if not d1:
            d1 = info["base"]

        # =========================
        # ESTADO
        # =========================

        if d1["estado_pago"] in ["pagado", "aprobado"]:

            estado_txt = "Pagado"

        elif d1["estado_pago"] == "bonificado":

            estado_txt = "Bonificado"

        elif d1["estado_pago"] == "vencido":

            estado_txt = "Vencido"

        elif d1["estado_pago"] == "gratis":

            estado_txt = "Gratis"

        else:

            estado_txt = "Pendiente"

        # =========================
        # DATOS CORREDOR 1
        # =========================

        edad1 = edad_exportada(d1["fecha_nac"], d1)

        talle1 = (
            d1["talle_remera_participante"]
            or d1["talle_remera"]
            or ""
        )

        # =========================
        # DATOS CORREDOR 2
        # =========================

        if d2:

            edad2 = edad_exportada(d2["fecha_nac"], d2, False)

            talle2 = (
                d2["talle_remera_participante"]
                or d2["talle_remera"]
                or ""
            )

        else:

            edad2 = ""
            talle2 = ""

        # =========================
        # RESPUESTAS EXTRA
        # =========================

        resp_dict = respuestas_por_inscripcion.get(
            inscripcion_id,
            {}
        )

        # =========================
        # UNA SOLA FILA
        # =========================

        fila = [

            # =====================
            # DATOS GENERALES
            # =====================

            d1["evento"],
            d1["numero_inscripcion"],

            # =====================
            # CORREDOR 1
            # =====================

            d1["nombre"] or "",
            d1["apellido"] or "",
            int(d1["dni"]) if d1["dni"] else "",
            d1["email"] or "",
            d1["celular"] or "",

            d1["fecha_nac"].strftime("%d/%m/%Y")
                if d1["fecha_nac"] else "",

            edad1,

            d1["genero"] or "",
            d1["categoria"] or "",
            d1["provincia"] or "",
            d1["pais"] or "",
            d1["ciudad"] or "",
            d1["direccion"] or "",
            d1["team"] or "",
            talle1,

            # =====================
            # CORREDOR 2
            # =====================

            d2["nombre"] if d2 else "",
            d2["apellido"] if d2 else "",
            int(d2["dni"]) if d2 and d2["dni"] else "",
            d2["email"] if d2 else "",
            d2["celular"] if d2 else "",

            (
                d2["fecha_nac"].strftime("%d/%m/%Y")
                if d2 and d2["fecha_nac"]
                else ""
            ),

            edad2,

            d2["genero"] if d2 else "",
            d2["categoria"] if d2 else "",
            d2["provincia"] if d2 else "",
            d2["pais"] if d2 else "",
            d2["ciudad"] if d2 else "",
            d2["direccion"] if d2 else "",
            d2["team"] if d2 else "",
            talle2,

            # =====================
            # DATOS INSCRIPCIÓN
            # =====================

            d1["distancia"],
            estado_txt,

            d1["monto_pagado"]
                or "",

            (
                d1["fecha_pago"].strftime("%d/%m/%Y %H:%M")
                if d1["fecha_pago"]
                else ""
            ),

            (
                d1["fecha_inscripcion"].strftime("%d/%m/%Y %H:%M")
                if d1["fecha_inscripcion"]
                else ""
            ),

            d1["dorsal"] or ""
        ]

        if not incluir_corredor_2:
            del fila[inicio_corredor_2:fin_corredor_2]

        # =========================
        # CAMPOS EXTRA
        # =========================

        for campo in campos_extra:

            fila.append(
                resp_dict.get(
                    campo["id"],
                    ""
                )
            )

        # =========================
        # AGREGAR FILA
        # =========================

        ws.append(fila)

    # =========================
    # GUARDAR EN MEMORIA
    # =========================

    output = io.BytesIO()

    wb.save(output)

    output.seek(0)

    import re

    nombre_limpio = re.sub(
        r'[^a-zA-Z0-9]+',
        '_',
        nombre_evento
    ).lower()

    return send_file(
        output,
        download_name=f"participantes_{nombre_limpio}.xlsx",
        as_attachment=True,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )

@organizador_bp.route("/evento/<int:evento_id>/exportar_seguro")
def exportar_seguro(evento_id):

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # nombre evento
    cursor.execute("SELECT nombre FROM eventos WHERE id = %s", (evento_id,))
    evento = cursor.fetchone()
    nombre_evento = evento["nombre"]

    # datos simples para seguro
    cursor.execute("""
    SELECT
        e.nombre AS evento,
        p.apellido,
        p.nombre,
        p.dni,
        p.fecha_nac,
        i.fecha_inscripcion, i.edad_evento,
        p.genero,
        p.ciudad,
        d.nombre AS distancia,
        i.estado_pago,
        EXISTS (
            SELECT 1 FROM pagos pay
            WHERE pay.inscripcion_id = i.id
              AND pay.estado IN ('aprobado','pagado')
        ) AS pago_confirmado
    FROM inscripciones i
    JOIN personas p ON p.id = i.persona_id
    JOIN distancias d ON d.id = i.distancia_id
    JOIN eventos e ON e.id = i.evento_id
    WHERE i.evento_id = %s
    """, (evento_id,))

    datos = cursor.fetchall()
    evento_edad = datos_edad_evento(cursor, evento_id)
    cursor.close()
    conn.close()

    # crear excel
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Seguro"

    # encabezados
    ws.append([
        "Evento",
        "Apellido",
        "Nombre",
        "DNI",
        "Fecha Nacimiento",
        "Edad",
        "Género",
        "Ciudad",
        "Distancia",
        "Estado inscripción",
        "Pago confirmado"
    ])

    from datetime import date

    for d in datos:

        # calcular edad
        edad = ""
        if d["fecha_nac"]:
            edad = edad_inscripcion(d["fecha_nac"], evento_edad, d)

        ws.append([
            d["evento"],
            d["apellido"],
            d["nombre"],
            int(d["dni"]) if d["dni"] else "",
            d["fecha_nac"].strftime("%d/%m/%Y") if d["fecha_nac"] else "",
            edad,
            d["genero"] or "",
            d["ciudad"] or "",
            d["distancia"],
            d["estado_pago"],
            "Sí" if d["pago_confirmado"] else "No"
        ])

    # guardar en memoria
    import io
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    # limpiar nombre evento
    import re
    nombre_limpio = re.sub(r'[^a-zA-Z0-9]+', '_', nombre_evento).lower()

    return send_file(
        output,
        download_name=f"seguro_{nombre_limpio}.xlsx",
        as_attachment=True,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
