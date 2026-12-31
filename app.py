from flask import Flask, request
from db import get_db_connection
from almacenamiento import servir_archivo, url_archivo, ErrorAlmacenamiento, ArchivoInvalido
from cupones import reservar_uso_cupon
from stock_remeras import (
    contar_seleccionados,
    consultar_stock_talles,
    estado_revision_pago,
    obtener_talles_comprometidos,
    obtener_talles_inscripcion,
    reserva_requiere_reactivacion,
    validar_stock_talles,
)
from datetime import date, datetime
from edades import (CRITERIOS, INSCRIPCION, calcular_edad, dentro_de_limites, columna_disponible,
                    validar_edades_participantes,
                    criterio_formulario, advertencia_cambio, AVISO_CAMBIO, CONFIRMAR_CAMBIO, selector_criterio)
from zoneinfo import ZoneInfo

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024
app.secret_key = "12356"
from routes.organizador import organizador_bp
from routes.dorsales import bp as dorsales_bp
from routes.categorias import bp as categorias_bp
from routes.asignacion_categorias import bp as asignacion_categorias_bp
from routes.eventos import eventos_bp
from flask import session, redirect, url_for
import re
from routes.pagos import pagos_bp
app.register_blueprint(pagos_bp)
import os
import mercadopago
import requests
from flask import request
from decimal import Decimal
from flask import send_from_directory
import os
from mail import enviar_confirmacion, prueba_mail
from mail import enviar_mail
from flask import Blueprint, render_template, request, redirect, session
from db import get_db_connection

BASE_URL = os.getenv("BASE_URL", "http://localhost:5000")
print("🔥 BASE_URL EN PRODUCCION:", BASE_URL)
import qrcode
import base64
from io import BytesIO
from routes.admin import admin_bp
app.register_blueprint(admin_bp)
def generar_qr_base64(texto):
    img = qrcode.make(texto)

    buffer = BytesIO()
    img.save(buffer, format="PNG")

    return base64.b64encode(buffer.getvalue()).decode()

def slugify(texto):
    texto = texto.lower()
    texto = re.sub(r'[^a-z0-9\s-]', '', texto)
    texto = texto.replace(" ", "-")
    return texto

app.register_blueprint(organizador_bp)
app.register_blueprint(dorsales_bp)
app.register_blueprint(categorias_bp)
app.register_blueprint(asignacion_categorias_bp)
app.register_blueprint(eventos_bp)
print("🔥 VERSION NUEVA 1.6.17 🔥")

def layout(contenido, menu=True, evento_id=None, eventos=None):

    salida = ""
    menu_html = ""

    if menu:
        menu_html = """
        <div style="
        width:200px;
        background:#f0f0f0;
        padding:20px;
        height:100vh;
        ">
        <h3>Menú</h3>
        """
        

        if evento_id:
            menu_html += f"""
            <a href="/organizador">📋 Eventos</a>
            <a href="/evento/{evento_id}/panel">Panel</a><br><br>
            <a href="/evento/{evento_id}/inscriptos">Inscriptos</a><br><br>
            <a href="/evento/{evento_id}/dorsales/masiva">🏷️ Asignación masiva de dorsales</a><br><br>
            <a href="/evento/{evento_id}/categorias">🏅 Categorías</a><br><br>
            <a href="/evento/{evento_id}/categorias/masiva">Asignación masiva de categorías</a><br><br>
            <a href="/evento/{evento_id}/exportar">Exportar inscriptos</a><br><br>
            <a href="/evento/{evento_id}/exportar_seguro">Exportar seguro</a><br><br>
            <a href="/evento/{evento_id}/cupones">🎟️ Cupones de descuento</a><br><br>
            <a href="/evento/{evento_id}/talles_form">👕 Configurar talles</a><br><br>
            <a href="/evento/{evento_id}/estadisticas">📊 Estadísticas</a><br><br>

            <hr>

            <b>💳 MercadoPago</b><br>
            <a href="/conectar_mp">🔗 Conectar MercadoPago</a><br><br>
            """
            

        menu_html += """
        
               

        </div>
        """
    

    return f"""
    <html>
    <body style="font-family:Arial;margin:0">

    <div style="
    background:#222;
    color:white;
    padding:10px 20px;
    display:flex;
    justify-content:space-between;
    align-items:center;
    ">

    <div style="display:flex; align-items:center;">

        <a href="/" style="
            display:flex;
            align-items:center;
            color:white;
            text-decoration:none;
        ">

            <img src="/static/logo.png"
                style="height:60px">

            <span style="
                font-size:22px;
                font-weight:bold;
                letter-spacing:1px;
                margin-left:15px;
            ">
                Zona Corredor
            </span>

        </a>

        <a href="/admin/login"
        title=""
        style="
                width:6px;
                height:6px;
                border-radius:50%;
                background:#222;
                margin-left:8px;
                display:block;
                transition:.2s;
        "
        onmouseover="this.style.background='#5dade2';this.style.transform='scale(1.4)'"
        onmouseout="this.style.background='#222';this.style.transform='scale(1)'">
        </a>

    </div>
    <div>
        

        
    </div>
        <div style="display:flex;align-items:center;gap:14px;">

        <a href="/perfil" style="
        color:white;
        text-decoration:none;
        padding:8px 14px;
        background:#444;
        border-radius:8px;
        font-weight:bold;
        ">
        👤 Perfil
        </a>

        <a href="mailto:zonacorredor@gmail.com" style="
        color:#ddd;
        text-decoration:none;
        font-size:14px;
        ">
        📧 zonacorredor@gmail.com
        </a>

        <a href="/" style="
        color:white;
        text-decoration:none;
        padding:6px 10px;
        ">
        Eventos
        </a>

        <a href="/organizador" style="
        color:white;
        text-decoration:none;
        padding:6px 10px;
        ">
        Organizadores
        </a>

    </div>

    </div>

    

    <div style="display:flex">

    {menu_html}

    <div style="padding:20px;width:100%">
    {contenido}
    </div>

    </div>
    
    </body>
    </html>
    """


from urllib.parse import urlencode
@app.route("/perfil")
def perfil():

    if "organizador_id" not in session:
        return redirect("/login")

    return """
    <html>
    <body style='font-family:Arial;background:#f5f5f5;margin:0;padding:40px;'>

    <div style='max-width:700px;margin:auto;background:white;
    padding:30px;border-radius:12px;
    box-shadow:0 4px 15px rgba(0,0,0,0.08);'>

        <h1 style='margin-top:0;'>👤 Mi Perfil</h1>

        <p><b>Datos de cuenta</b></p>

        <p>✉️ Email: zonacorredor@gmail.com</p>
        <p>🏁 Tipo: Organizador</p>

        <hr style='margin:25px 0'>

        <a href="/editar_perfil" style="
        display:inline-block;
        padding:12px 18px;
        background:#1976d2;
        color:white;
        text-decoration:none;
        border-radius:8px;
        margin-right:10px;
        ">
        ✏️ Editar datos
        </a>

        <a href="/cambiar_password" style="
        display:inline-block;
        padding:12px 18px;
        background:#444;
        color:white;
        text-decoration:none;
        border-radius:8px;
        ">
        🔒 Cambiar contraseña
        </a>

    </div>

    </body>
    </html>
    """
@app.errorhandler(ErrorAlmacenamiento)
def error_almacenamiento(error):
    return "No se pudo guardar el archivo. Verificá el volumen persistente e intentá nuevamente.", 503


@app.errorhandler(ArchivoInvalido)
def error_archivo_invalido(error):
    return str(error), 400


@app.route("/evento_imagen/<path:nombre>")
def evento_imagen(nombre):
    return servir_archivo("eventos", nombre)


@app.route("/mapa_archivo/<path:nombre>")
@app.route("/static/mapas/<path:nombre>")
def mapa_archivo(nombre):
    return servir_archivo("mapas", nombre)


@app.route("/documento_archivo/<path:nombre>")
@app.route("/static/documentos/<path:nombre>")
def documento_archivo(nombre):
    return servir_archivo("documentos", nombre)


@app.route("/editar_perfil", methods=["GET","POST"])
def editar_perfil():

    if "organizador_id" not in session:
        return redirect("/login")

    org_id = session["organizador_id"]

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == "POST":

        nombre = request.form["nombre"]
        email = request.form["email"]
        contacto = request.form["contacto"]
        telefono = request.form["telefono"]

        cursor.execute("""
        UPDATE organizadores
        SET nombre=%s,
            email=%s,
            contacto=%s,
            telefono=%s
        WHERE id=%s
        """, (
            nombre,
            email,
            contacto,
            telefono,
            org_id
        ))

        conn.commit()
        cursor.close()
        conn.close()
        return redirect("/editar_perfil?ok=1")
    
    cursor.execute("""
    SELECT *
    FROM organizadores
    WHERE id=%s
    """, (org_id,))

    org = cursor.fetchone()

    cursor.close()
    conn.close()
    guardado = request.args.get("ok")
    
    return f"""
    <html>
    <body style="font-family:Arial;background:#f5f5f5;padding:40px;">

    <div style="
    max-width:700px;
    margin:auto;
    background:white;
    padding:30px;
    border-radius:12px;
    box-shadow:0 4px 15px rgba(0,0,0,0.08);
    ">

    <h1>✏️ Editar Perfil</h1>

    <form method="POST">

        <label>Nombre</label><br>
        <input name="nombre" value="{org['nombre']}" style="width:100%;padding:10px;"><br><br>

        <label>Email</label><br>
        <input name="email" value="{org['email']}" style="width:100%;padding:10px;"><br><br>

        <label>Contacto</label><br>
        <input name="contacto" value="{org.get('contacto','')}" style="width:100%;padding:10px;"><br><br>

        <label>Teléfono</label><br>
        <input name="telefono" value="{org.get('telefono','')}" style="width:100%;padding:10px;"><br><br>

        <button type="submit" style="
        background:#1976d2;
        color:white;
        border:none;
        padding:12px 20px;
        border-radius:8px;
        cursor:pointer;
        ">
        💾 Guardar cambios
        </button>

        <a href="/perfil" style="
        margin-left:10px;
        text-decoration:none;
        color:#333;
        ">
        Volver
        </a>
        {"<div style='background:#dff0d8;color:#2e7d32;padding:12px 15px;border-radius:8px;margin-bottom:20px;font-weight:bold;'>✅ Datos actualizados correctamente</div>" if guardado else ""}
        
    </form>

    </div>
    </body>
    </html>
    """
@app.route("/conectar_mp")
def conectar_mp():
    organizador_id = session.get("organizador_id")

    if not organizador_id:
        return redirect("/login")  # 🔥 ESTO FALTABA

    params = {
        "client_id": os.getenv("MP_CLIENT_ID"),
        "response_type": "code",
        "scope": "read write offline_access",
        "state": str(organizador_id),
        "redirect_uri": f"{os.getenv('BASE_URL')}/mp_callback"
    }

    url = "https://auth.mercadopago.com.ar/authorization?" + urlencode(params)

    return redirect(url)
@app.route("/cambiar_password", methods=["GET","POST"])
def cambiar_password():

    if "organizador_id" not in session:
        return redirect("/login")

    org_id = session["organizador_id"]

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    mensaje = ""

    if request.method == "POST":

        actual = request.form["actual"]
        nueva = request.form["nueva"]
        repetir = request.form["repetir"]

        cursor.execute("""
        SELECT password
        FROM organizadores
        WHERE id=%s
        """, (org_id,))

        org = cursor.fetchone()

        if actual != org["password"]:
            mensaje = "❌ Contraseña actual incorrecta"

        elif nueva != repetir:
            mensaje = "❌ Las nuevas contraseñas no coinciden"

        elif len(nueva) < 4:
            mensaje = "❌ La nueva contraseña es muy corta"

        else:
            cursor.execute("""
            UPDATE organizadores
            SET password=%s
            WHERE id=%s
            """, (nueva, org_id))

            conn.commit()
            mensaje = "✅ Contraseña actualizada correctamente"

    cursor.close()
    conn.close()

    return f"""
    <html>
    <body style="font-family:Arial;background:#f5f5f5;padding:40px;">

    <div style="
    max-width:600px;
    margin:auto;
    background:white;
    padding:30px;
    border-radius:12px;
    box-shadow:0 4px 15px rgba(0,0,0,0.08);
    ">

    <h1>🔒 Cambiar contraseña</h1>

    {"<div style='background:#eef;padding:12px;border-radius:8px;margin-bottom:20px;'>" + mensaje + "</div>" if mensaje else ""}

    <form method="POST">

        <label>Contraseña actual</label><br>
        <input type="password" name="actual" style="width:100%;padding:10px;"><br><br>

        <label>Nueva contraseña</label><br>
        <input type="password" name="nueva" style="width:100%;padding:10px;"><br><br>

        <label>Repetir nueva contraseña</label><br>
        <input type="password" name="repetir" style="width:100%;padding:10px;"><br><br>

        <button type="submit" style="
        background:#333;
        color:white;
        border:none;
        padding:12px 20px;
        border-radius:8px;
        cursor:pointer;
        ">
        🔒 Guardar contraseña
        </button>

        <a href="/perfil" style="margin-left:15px;text-decoration:none;color:#333;">
        Volver
        </a>

    </form>

    </div>
    </body>
    </html>
    """
@app.route("/mp_callback")
def mp_callback():
    code = request.args.get("code")
    organizador_id = request.args.get("state")

    if not code:
        return f"ERROR MP: {request.args}"

    url = "https://api.mercadopago.com/oauth/token"

    payload = {
        "client_id": os.getenv("MP_CLIENT_ID"),  # 🔥 FIX ACÁ
        "client_secret": os.getenv("MP_CLIENT_SECRET"),
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": f"{os.getenv('BASE_URL')}/mp_callback"  # 🔥 también consistente
    }

    headers = {
        "Content-Type": "application/x-www-form-urlencoded"
    }

    response = requests.post(url, data=payload, headers=headers)
    data = response.json()

    print("MP TOKEN:", data)

    if "access_token" not in data:
        return f"ERROR TOKEN: {data}"

    access_token = data["access_token"]

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
    UPDATE organizadores
    SET access_token_mp = %s
    WHERE id = %s
    """, (access_token, organizador_id))

    conn.commit()
    cursor.close()
    conn.close()

    return "MP conectado correctamente 🎉"
@app.route("/pago_exitoso")
def pago_exitoso():
    return """
    <div style="
    max-width:420px;
    margin:60px auto;
    background:white;
    padding:25px;
    border-radius:14px;
    box-shadow:0 10px 25px rgba(0,0,0,.12);
    text-align:center;
    font-family:Arial;
    ">
    <h2>✅ Pago exitoso</h2>
    <p>Tu inscripción fue abonada correctamente.</p>
    <br>
    <a href="/">
        <button style="
        padding:10px 18px;
        border:none;
        border-radius:8px;
        cursor:pointer;
        ">
        Volver al inicio
        </button>
    </a>
    </div>
    """
@app.route("/pago_error")
def pago_error():
    return "<h2>❌ El pago fue cancelado o rechazado</h2>"

@app.route("/pago_pendiente")
def pago_pendiente():
    return "<h2>🟡 El pago quedó pendiente</h2>"
@app.route("/webhook_mp", methods=["POST"])
def webhook_mp():

    data = request.json
    print("WEBHOOK:", data)

    if not data or "data" not in data or "id" not in data["data"]:
        return "ok", 200

    payment_id = data["data"]["id"]

    # 🔥 PRIMERO consultar MP
    sdk = mercadopago.SDK(os.getenv("MP_ACCESS_TOKEN"))
    payment = sdk.payment().get(payment_id)
    info = payment["response"]

    print("PAGO INFO:", info)

    # 🔥 obtener inscripcion correcta
    inscripcion_id = info.get("external_reference")

    if not inscripcion_id:
        return "ok", 200

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
    SELECT
        i.id AS inscripcion_id,
        i.evento_id,
        i.estado_pago,
        i.talle_remera,
        d.incluye_remera,
        o.access_token_mp
    FROM inscripciones i
    JOIN eventos e ON e.id = i.evento_id
    JOIN distancias d ON d.id = i.distancia_id
    JOIN organizadores o ON o.id = e.organizador_id
    WHERE i.id = %s
    LIMIT 1
    """, (inscripcion_id,))

    fila = cursor.fetchone()

    if not fila or not fila["access_token_mp"]:
        cursor.close()
        conn.close()
        return "ok", 200

    inscripcion_id = fila["inscripcion_id"]
    access_token = fila["access_token_mp"]

    # 🔥 consultar con token correcto
    sdk = mercadopago.SDK(access_token)
    payment = sdk.payment().get(payment_id)
    info = payment["response"]

    if info.get("status") == "approved":

        from datetime import datetime
        from zoneinfo import ZoneInfo

        comprobante = info.get("id")

        # 💰 MONTO REAL
        monto_bruto = float(info.get("transaction_amount", 0))

        # calcular neto y comisión
        monto_neto = round(monto_bruto / 1.03, 2)
        comision = round(monto_bruto - monto_neto, 2)

        fecha_mp = info.get("date_approved")

        dt = datetime.fromisoformat(fecha_mp.replace("Z", "+00:00"))
        fecha_arg = dt.astimezone(
            ZoneInfo("America/Argentina/Buenos_Aires")
        )

        cursor.execute("""
        UPDATE pagos
        SET estado = 'aprobado',
            monto = %s,
            comision = %s,
            referencia_externa = %s,
            fecha_confirmacion = %s
        WHERE inscripcion_id = %s
        AND estado = 'pendiente'
        """, (
            monto_neto,   # 👈 lo que gana el organizador
            comision,     # 👈 comisión real
            comprobante,
            fecha_arg.strftime("%Y-%m-%d %H:%M:%S"),
            inscripcion_id
        ))

        conn.commit()

        reserva_confirmada = True
        talles = []
        if fila["incluye_remera"]:
            talles = obtener_talles_inscripcion(cursor, inscripcion_id)
            if talles:
                reserva_confirmada, _motivo = validar_stock_talles(
                    cursor,
                    fila["evento_id"],
                    talles,
                    excluir_inscripcion_id=inscripcion_id,
                    permitir_inactivos=contar_seleccionados(talles),
                )
            else:
                reserva_confirmada = False

        cursor.execute("""
            SELECT estado_pago
            FROM inscripciones
            WHERE id = %s
            FOR UPDATE
        """, (inscripcion_id,))
        estado_actual = cursor.fetchone()["estado_pago"]

        if estado_actual not in ("pagado", "aprobado", "bonificado", "gratis"):
            if reserva_confirmada:
                cursor.execute("""
                    UPDATE inscripciones
                    SET estado_pago = 'pagado'
                    WHERE id = %s
                """, (inscripcion_id,))
            else:
                # El cobro queda aprobado en pagos. La inscripción sigue
                # vencida para que no consuma stock y aparezca en revisión.
                cursor.execute("""
                    UPDATE inscripciones
                    SET estado_pago = 'vencido'
                    WHERE id = %s
                """, (inscripcion_id,))
            conn.commit()
        else:
            reserva_confirmada = False

        if not reserva_confirmada:
            cursor.close()
            conn.close()
            return "ok", 200

        # -------------------------
        # ENVIAR MAIL CONFIRMACION
        # -------------------------

        cursor.execute("""
        SELECT
            p.email,
            p.nombre,
            p.dni,
            i.numero_inscripcion AS numero,
            c.nombre AS distancia,
            e.nombre AS evento,
            e.fecha,
            e.imagen
        FROM inscripciones i
        JOIN personas p ON p.id = i.persona_id
        JOIN distancias c ON c.id = i.distancia_id
        JOIN eventos e ON e.id = i.evento_id
        WHERE i.id = %s
        """, (inscripcion_id,))

        datos_mail = cursor.fetchone()

        if datos_mail:

            imagen_evento = datos_mail["imagen"] if datos_mail["imagen"] else "evento.jpg"
            fecha_evento = datos_mail["fecha"].strftime("%d/%m/%Y")

            enviar_confirmacion(
                datos_mail["email"],
                datos_mail["nombre"],
                datos_mail["dni"],
                datos_mail["evento"],
                fecha_evento,
                datos_mail["distancia"],
                datos_mail["numero"],
                f"{BASE_URL.rstrip('/')}{url_archivo('eventos', imagen_evento)}"
            )

    cursor.close()
    conn.close()

    return "ok", 200
@app.route("/pagar_mp/<numero>")
def pagar_mp(numero):

    import mercadopago
    from db import get_db_connection

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Buscar inscripción + precio + token organizador
    cursor.execute("""
    SELECT
        i.id,
        i.numero_inscripcion,
        i.estado_pago,
        EXISTS (
            SELECT 1 FROM pagos pay
            WHERE pay.inscripcion_id = i.id
              AND pay.estado IN ('aprobado', 'pagado')
        ) AS pago_confirmado,
        CASE
            WHEN i.estado_pago = 'pendiente'
             AND i.fecha_inscripcion < DATE_SUB(NOW(), INTERVAL 15 DAY)
            THEN 1 ELSE 0
        END AS reserva_vencida,
        i.cupon_id,
        d.precio,
        d.fecha_inicio_inscripcion,
        d.fecha_fin_inscripcion,
        c.descuento,
        o.access_token_mp

    FROM inscripciones i

    JOIN distancias d
        ON d.id = i.distancia_id

    JOIN eventos e
        ON e.id = i.evento_id

    JOIN organizadores o
        ON o.id = e.organizador_id

    LEFT JOIN cupones c
        ON c.id = i.cupon_id
        AND c.activo = 1
        AND CURDATE() BETWEEN c.fecha_desde AND c.fecha_hasta

    WHERE i.numero_inscripcion = %s
    """, (numero,))

    ins = cursor.fetchone()

    cursor.close()
    conn.close()

    
    if not ins:
        return "Inscripción no encontrada"

    if ins["pago_confirmado"]:
        return "Pago aprobado. La inscripción requiere revisión manual y no admite un nuevo pago."

    if ins["estado_pago"] in ("pagado", "aprobado", "bonificado", "gratis"):
        return "Esta inscripción ya tiene el pago confirmado."

    if ins["estado_pago"] == "vencido" or ins["reserva_vencida"]:
        return f"""
        <h2>La reserva de la inscripción venció.</h2>
        <p>Reactivala y comprobá el stock antes de generar un nuevo pago.</p>
        <a href="/reactivar_pago/{numero}">Revisar disponibilidad y reactivar</a>
        """

    if not ins["access_token_mp"]:
        return "El organizador no tiene Mercado Pago conectado"

    from datetime import datetime

    ahora = date.today()

    if ins["fecha_inicio_inscripcion"] and ahora < ins["fecha_inicio_inscripcion"]:
        return "Las inscripciones para esta distancia todavía no comenzaron."

    if ins["fecha_fin_inscripcion"] and ahora > ins["fecha_fin_inscripcion"]:
        return f"""
        <div style="
        max-width:500px;
        margin:80px auto;
        padding:30px;
        background:white;
        border-radius:12px;
        box-shadow:0 4px 15px rgba(0,0,0,.15);
        text-align:center;
        font-family:Arial;
        ">
            <h2>⏰ Inscripciones cerradas</h2>
            <p>La fecha de inscripción para esta distancia ya finalizó.</p>
            <br>
            <button onclick="history.back()">Volver</button>
        </div>
        """

    inscripcion_id = ins["id"]
    precio_original = float(ins["precio"])

    
    precio = precio_original

    # 🎟️ aplicar cupón
    if ins["descuento"]:

        descuento = float(ins["descuento"])

        precio = precio * (1 - (descuento / 100))

    # redondear
    precio = round(precio, 2)

    # 💰 comisión 3%
    comision = round(precio * 0.035, 2)

    # 💳 total final
    precio_final = round(precio + comision, 2)

    print("================================")
    print("INSCRIPCION:", numero)
    print("PRECIO ORIGINAL:", precio_original)
    print("DESCUENTO:", ins["descuento"])
    print("PRECIO CON DESCUENTO:", precio)
    print("COMISION:", comision)
    print("TOTAL MP:", precio_final)
    print("================================")

    access_token = ins["access_token_mp"]

    # Cobra con token del organizador
    sdk = mercadopago.SDK(access_token)

    preference_data = {
        "items": [
            {
                "title": f"Inscripción {numero}",
                "quantity": 1,
                "currency_id": "ARS",
                "unit_price": precio_final
            }
        ],

        # 🔥 SPLIT REAL
        "marketplace_fee": comision,

        "external_reference": str(inscripcion_id),

        "back_urls": {
            "success": f"{BASE_URL}/pago_exitoso",
            "failure": f"{BASE_URL}/pago_error",
            "pending": f"{BASE_URL}/pago_pendiente"
        },

        "auto_return": "approved",
        "notification_url": f"{BASE_URL}/webhook_mp"
    }

    preference_response = sdk.preference().create(preference_data)

    

    if preference_response["status"] != 201:
        return str(preference_response)

    preference = preference_response["response"]

    if "init_point" not in preference:
        return str(preference)

    return redirect(preference["init_point"])
@app.route("/evento/<int:evento_id>/pagar", methods=["GET", "POST"])
def pagar_evento(evento_id):

    from db import get_db_connection

    if request.method == "GET":
        return f"""
        <h2>Pagar inscripción</h2>

        <form method="POST">
            DNI:<br>
            <input type="text" name="dni" required><br><br>

            <button>Buscar inscripción</button>
        </form>
        """

    dni = request.form.get("dni")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
    SELECT 
        p.nombre,
        p.apellido,           
        i.numero_inscripcion,
        i.estado_pago,
        d.nombre as distancia,
        d.precio,
        i.id as inscripcion_id,
        EXISTS (
            SELECT 1 FROM pagos pay
            WHERE pay.inscripcion_id = i.id
              AND pay.estado IN ('aprobado', 'pagado')
        ) AS pago_confirmado
    FROM inscripciones i
    JOIN personas p ON p.id = i.persona_id
    JOIN distancias d ON d.id = i.distancia_id
    WHERE p.dni = %s
    AND i.evento_id = %s
    AND i.estado_pago != 'pagado'
    """, (dni, evento_id))

    inscripciones = cursor.fetchall()
    if not inscripciones:
        return """
        <div style="
        max-width:420px;
        margin:80px auto;
        background:white;
        padding:30px;
        border-radius:14px;
        box-shadow:0 10px 25px rgba(0,0,0,.12);
        text-align:center;
        font-family:Arial;
        ">

        <h2>💳 Pago de inscripción</h2>

        <p style="font-size:18px;">✅ No hay pagos pendientes</p>
        <p>Tu inscripción ya está al día.</p>

        <br>

        <button onclick="history.back()" style="
        padding:10px 18px;
        border:none;
        border-radius:8px;
        cursor:pointer;
        ">
        Cerrar
        </button>

        </div>
        """
    cursor.close()
    conn.close()

    salida = ""

    for i in inscripciones:

        estado = i["estado_pago"]
        precio = float(i["precio"])
        nombre = i["nombre"] + " " + i["apellido"]

        if i["pago_confirmado"]:
            estado_texto = "⚠️ Pago aprobado - revisar inscripción antes de pagar nuevamente"
            boton = ""
        elif precio == 0:
            estado_texto = "💰 Inscripción gratuita ✅"
            boton = ""
        elif estado == "bonificado":
            estado_texto = """
            <span style="
                background:#2196F3;
                color:white;
                padding:8px 16px;
                border-radius:10px;
                font-weight:bold;
                display:inline-block;
                font-size:16px;
            ">
            BONIFICADO
            </span>
            """
            boton = ""

        elif estado == "pagado":
            estado_texto = "💰 Pago confirmado ✅"
            boton = ""

        elif estado == "pendiente":

            estado_texto = "💰 Pago pendiente 🟡"

            boton = f"""
            <br><br>
            <a href="/pagar_mp/{i['numero_inscripcion']}">
                <button style="
                padding:12px 24px;
                background:#ff9800;
                color:white;
                border:none;
                border-radius:8px;
                font-size:16px;
                cursor:pointer;
                ">
                💳 Pagar ahora
                </button>
            </a>
            """

        elif estado == "vencido":

            estado_texto = """
            <span style="
                background:#d32f2f;
                color:white;
                padding:8px 16px;
                border-radius:10px;
                font-weight:bold;
                display:inline-block;
                font-size:16px;
            ">
            🔴 Pago vencido
            </span>

            <br><br>

            Tu orden de pago venció.<br>
            Generá una nueva para completar la inscripción.
            """

            boton = f"""
            <br><br>
            <a href="/reactivar_pago/{i['numero_inscripcion']}">
                <button style="
                padding:12px 24px;
                background:#1976d2;
                color:white;
                border:none;
                border-radius:8px;
                font-size:16px;
                cursor:pointer;
                ">
                🔄 Generar nuevo pago
                </button>
            </a>
            """

        else:

            estado_texto = estado
            boton = ""        
       
        salida += f"""
        <div style="
        max-width:420px;
        margin:60px auto;
        background:white;
        padding:25px;
        border-radius:14px;
        box-shadow:0 10px 25px rgba(0,0,0,.12);
        text-align:center;
        font-family:Arial;
        ">

        <h2>💳 Pago de inscripción</h2>

        <h3>{nombre.upper()}</h3>

        <p>🏃 Inscripción confirmada</p>
        <p>🎽 {i['distancia']}</p>
        <p>{estado_texto}</p>

        {boton}

        <br><br>

        <button onclick="history.back()" style="
        padding:10px 18px;
        border:none;
        border-radius:8px;
        cursor:pointer;
        ">
        Cerrar
        </button>

        </div>
        """

    return salida
@app.route("/reactivar_pago/<numero>")
def reactivar_pago(numero):

    from datetime import datetime

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Buscar la inscripción y la fecha de cierre de la distancia
    cursor.execute("""
    SELECT
        i.id,
        i.evento_id,
        i.estado_pago,
        i.fecha_inscripcion,
        i.talle_remera,
        d.incluye_remera,
        CASE
            WHEN i.estado_pago = 'pendiente'
             AND i.fecha_inscripcion < DATE_SUB(NOW(), INTERVAL 15 DAY)
            THEN 1 ELSE 0
        END AS reserva_vencida,
        d.fecha_inicio_inscripcion,
        d.fecha_fin_inscripcion
    FROM inscripciones i
    JOIN distancias d
        ON d.id = i.distancia_id
    WHERE i.numero_inscripcion = %s
    """, (numero,))

    ins = cursor.fetchone()

    if not ins:
        cursor.close()
        conn.close()
        return "Inscripción no encontrada"

    if ins["estado_pago"] in ("pagado", "aprobado", "bonificado", "gratis"):
        cursor.close()
        conn.close()
        return "Esta inscripción ya tiene el pago confirmado."

    reserva_vencida = reserva_requiere_reactivacion(
        ins["estado_pago"], ins["reserva_vencida"]
    )
    if not reserva_vencida:
        cursor.close()
        conn.close()
        return redirect(url_for("pagar_mp", numero=numero))

    ahora = date.today()

    if ins["fecha_inicio_inscripcion"] and ahora < ins["fecha_inicio_inscripcion"]:
        cursor.close()
        conn.close()
        return "Las inscripciones para esta distancia todavía no comenzaron."

    if ins["fecha_fin_inscripcion"] and ahora > ins["fecha_fin_inscripcion"]:
        cursor.close()
        conn.close()
        return f"""
        <div style="
        max-width:500px;
        margin:80px auto;
        padding:30px;
        background:white;
        border-radius:12px;
        box-shadow:0 4px 15px rgba(0,0,0,.15);
        text-align:center;
        font-family:Arial;
        ">
            <h2>⏰ Inscripciones cerradas</h2>
            <p>La fecha de inscripción para esta distancia ya finalizó.</p>
            <br>
            <button onclick="history.back()">Volver</button>
        </div>
        """

    if ins["incluye_remera"]:
        talles = obtener_talles_inscripcion(cursor, ins["id"])
        if talles:
            disponible, _motivo = validar_stock_talles(
                cursor,
                ins["evento_id"],
                talles,
                excluir_inscripcion_id=ins["id"],
                permitir_inactivos=contar_seleccionados(talles),
            )
        else:
            disponible = False
        if not disponible:
            conn.rollback()
            cursor.close()
            conn.close()
            return """
            <h2>No hay stock disponible para reactivar esta inscripción.</h2>
            <p>La inscripción y el pago no se modificaron.</p>
            """

    # Orden de bloqueo: stock, pago e inscripción. Los pagos manuales escriben
    # primero pagos y después inscripciones; mantener ese orden reduce deadlocks.
    cursor.execute("""
        SELECT id
        FROM pagos
        WHERE inscripcion_id = %s
          AND estado IN ('aprobado', 'pagado')
        FOR UPDATE
    """, (ins["id"],))
    if cursor.fetchall():
        conn.rollback()
        cursor.close()
        conn.close()
        return "Pago aprobado. La inscripción requiere revisión manual y no admite un nuevo pago."

    cursor.execute("""
        SELECT estado_pago, fecha_inscripcion
        FROM inscripciones
        WHERE id = %s
        FOR UPDATE
    """, (ins["id"],))
    estado_actual = cursor.fetchone()
    if not estado_actual:
        conn.rollback()
        cursor.close()
        conn.close()
        return "Inscripción no encontrada"

    sigue_vencida = reserva_requiere_reactivacion(
        estado_actual["estado_pago"]
    )
    if estado_actual["estado_pago"] == "pendiente":
        cursor.execute("""
            SELECT CASE
                WHEN fecha_inscripcion < DATE_SUB(NOW(), INTERVAL 15 DAY)
                THEN 1 ELSE 0
            END AS vencida
            FROM inscripciones
            WHERE id = %s
        """, (ins["id"],))
        sigue_vencida = reserva_requiere_reactivacion(
            estado_actual["estado_pago"], cursor.fetchone()["vencida"]
        )
    if not sigue_vencida:
        conn.rollback()
        cursor.close()
        conn.close()
        return redirect(url_for("pagar_mp", numero=numero))

    cursor.execute("""
    UPDATE inscripciones
    SET estado_pago='pendiente',
        fecha_inscripcion=NOW()
    WHERE id=%s
      AND (
          estado_pago='vencido'
          OR (
              estado_pago='pendiente'
              AND fecha_inscripcion < DATE_SUB(NOW(), INTERVAL 15 DAY)
          )
      )
    """, (ins["id"],))

    if cursor.rowcount != 1:
        conn.rollback()
        cursor.close()
        conn.close()
        return "La reserva cambió mientras se verificaba. Volvé a intentar."

    conn.commit()

    cursor.close()
    conn.close()

    return redirect(url_for("pagar_mp", numero=numero))  
@app.route("/evento/<int:evento_id>/verificar", methods=["POST"])
def verificar_evento(evento_id):

    dni = request.form.get("dni")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
    SELECT
        p.nombre,
        p.apellido,
        i.numero_inscripcion,
        i.estado_pago,
        d.nombre AS distancia,
        d.precio,
        i.id AS inscripcion_id,
        d.incluye_remera,
        EXISTS (
            SELECT 1 FROM pagos pay
            WHERE pay.inscripcion_id = i.id
              AND pay.estado IN ('aprobado', 'pagado')
        ) AS pago_confirmado
    FROM inscripciones i
    JOIN personas p ON p.id = i.persona_id
    JOIN distancias d ON d.id = i.distancia_id
    WHERE p.dni = %s
    AND i.evento_id = %s
    LIMIT 1
    """, (dni, evento_id))

    fila = cursor.fetchone()

    if not fila:
        cursor.close()
        conn.close()
        return """
        <div style="
        max-width:420px;
        margin:60px auto;
        background:white;
        padding:25px;
        border-radius:14px;
        box-shadow:0 10px 25px rgba(0,0,0,.12);
        text-align:center;
        font-family:Arial;
        ">
        <h2>🔍 Verificación</h2>
        <p>❌ No encontramos inscripción con ese DNI</p>
        <button onclick="history.back()">Cerrar</button>
        </div>
        """

    nombre = f"{fila['nombre']} {fila['apellido']}"
    distancia = fila["distancia"]
    precio = float(fila["precio"])
    estado_pago = fila["estado_pago"]
    pago_confirmado = bool(fila["pago_confirmado"])
    tipo_revision = None
    if pago_confirmado and estado_pago == "vencido":
        talles = obtener_talles_inscripcion(cursor, fila["inscripcion_id"])
        reserva_disponible = True
        if fila["incluye_remera"]:
            reserva_disponible, _ = consultar_stock_talles(
                cursor, evento_id, talles,
                excluir_inscripcion_id=fila["inscripcion_id"],
                permitir_inactivos=contar_seleccionados(talles),
            ) if talles else (False, "sin_configuracion")
        tipo_revision = estado_revision_pago(
            pago_confirmado, bool(fila["incluye_remera"]), reserva_disponible
        )
    cursor.close()
    conn.close()

    
    if pago_confirmado:
        if tipo_revision == "revisar_remera":
            estado = "⚠️ Pago aprobado - revisar disponibilidad de remera"
        elif estado_pago == "vencido":
            estado = "⚠️ Pago aprobado - inscripción requiere revisión manual"
        else:
            estado = "💰 Pago confirmado ✅"
        boton = ""

    elif precio == 0:

        estado = "💰 Inscripción gratuita ✅"
        boton = ""

    elif estado_pago in ["pagado", "aprobado"]:

        estado = "💰 Pago confirmado ✅"
        boton = ""

    elif estado_pago == "pendiente":

        estado = "💰 Pago pendiente 🟡"

        boton = f"""
        <br><br>
        <a href="/pagar_mp/{fila['numero_inscripcion']}">
            <button style="
            padding:12px 22px;
            background:#ff9800;
            color:white;
            border:none;
            border-radius:8px;
            cursor:pointer;
            ">
            💳 Pagar ahora
            </button>
        </a>
        """

    elif estado_pago == "vencido":

        estado = """
        <span style="
            background:#d32f2f;
            color:white;
            padding:8px 16px;
            border-radius:10px;
            font-weight:bold;
            display:inline-block;
        ">
        🔴 Pago vencido
        </span>

        <br><br>

        Tu orden de pago venció.<br>
        Generá una nueva para completar la inscripción.
        """

        boton = f"""
        <br><br>
        <a href="/reactivar_pago/{fila['numero_inscripcion']}">
            <button style="
            padding:12px 22px;
            background:#1976d2;
            color:white;
            border:none;
            border-radius:8px;
            cursor:pointer;
            ">
            🔄 Generar nuevo pago
            </button>
        </a>
        """

    else:

        estado = estado_pago
        boton = ""    

    return f"""
    <div style="
    max-width:420px;
    margin:60px auto;
    background:white;
    padding:25px;
    border-radius:14px;
    box-shadow:0 10px 25px rgba(0,0,0,.12);
    text-align:center;
    font-family:Arial;
    ">

    <h2>🔍 Verificación</h2>

    <h3>{nombre}</h3>

    <p>🏃 Inscripción confirmada</p>
    <p>🎽 {distancia}</p>
    <p>{estado}</p>

    {boton}

    <br><br>

    <button onclick="history.back()" style="
    padding:10px 18px;
    border:none;
    border-radius:8px;
    cursor:pointer;
    ">
    Cerrar
    </button>

    </div>
    """

     
@app.route("/")
def inicio():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Solo traemos eventos activos y futuros

    cursor.execute("""
    SELECT 
        e.id,
        e.nombre,
        e.fecha,
        e.lugar,
        e.provincia,
        e.hora,
        o.nombre AS organizador,
        e.imagen
    FROM eventos e
    LEFT JOIN organizadores o 
        ON e.organizador_id = o.id
    WHERE e.fecha >= CURDATE()
    AND e.activo = 1
    AND e.publicado = 1
    ORDER BY e.fecha ASC
    """)

    eventos = cursor.fetchall()
    cursor.close()
    conn.close()

    # Título principal
    salida = "<h1 style='text-align:center; color:#333; margin-top:30px;'>PRÓXIMOS EVENTOS</h1>"

    # CONTENEDOR FLEX: Esto alinea las tarjetas una al lado de la otra
    salida += """
    <div style='
        display: flex; 
        flex-wrap: wrap; 
        gap: 25px; 
        justify-content: center; 
        padding: 20px;
    '>
    """

    for e in eventos:
        imagen = e["imagen"] if e["imagen"] else "evento.jpg"
        
        # TARJETA INDIVIDUAL
        # ... dentro de tu bucle for e in eventos:

        salida += f"""
        <div style="
        position:relative;
        width:260px;
        background:#f8f8f8;
        border-radius:10px;
        overflow:hidden;
        box-shadow:0 3px 8px rgba(0,0,0,0.15);
        display:flex;
        flex-direction:column;
        ">
            <div style="position: relative;">
                <div style="
                    position: absolute;
                    top: 10px;
                    left: 10px;
                    background: #28a745;
                    color: white;
                    padding: 5px 12px;
                    border-radius: 20px;
                    font-size: 11px;
                    font-weight: bold;
                    z-index: 10;
                ">
                    PRÓXIMO
                </div>
                <img src="/evento_imagen/{imagen}" style="width:100%; height:180px; object-fit:cover; display:block;">
            </div>

            <div style="
                padding: 15px; 
                text-align: center; 
                display: flex; 
                flex-direction: column; 
                flex-grow: 1; /* Esto hace que este bloque ocupe todo el espacio sobrante */
            ">
                <b style="font-size: 18px; color: #222; min-height: 44px; display: block;">
                    {e['nombre']}
                </b>
                
                <p style="margin: 10px 0; color: #666; font-size: 14px;">
                    📍 {e['lugar']}<br>
                    ⏰ {e['hora']} hs<br>
                    👤 {e['organizador']}<br>
                    <span style="min-height: 1.2em; display: inline-block;">
                        {e['provincia'] if e['provincia'] else '&nbsp;'}
                    </span>
                </p>

                <div style="font-weight: bold; color: #1976d2; margin-bottom: 15px;">
                    📅 {e['fecha'].strftime('%d/%m/%Y')}
                </div>

                <div style="margin-top: auto;"> 
                    <a href="/evento/{e['id']}" style="
                        text-decoration: none;
                        background: #222;
                        color: white;
                        padding: 10px 25px;
                        border-radius: 5px;
                        display: inline-block;
                        font-size: 14px;
                        width: 80%; /* Para que todos tengan el mismo ancho si quieres */
                    ">
                        Ver evento
                    </a>
                </div>
            </div>
        </div>
        """
    salida += "</div>" # Cierre del contenedor flex

    return layout(salida, menu=False)

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "GET":
        return """
    <div style="max-width:400px;margin:80px auto;font-family:Arial">

    <h2 style="text-align:center">🔐 Ingresar</h2>

    <form method="POST" style="display:flex;flex-direction:column;gap:10px">

    <input type="email" name="email" placeholder="Email" required style="padding:10px">

    <div style="position:relative;">

    <input type="password" id="password" name="password"
    placeholder="Contraseña" required
    style="padding:10px;width:100%;box-sizing:border-box;">

    <button type="button" onclick="togglePassword()" style="
    position:absolute;
    right:8px;
    top:7px;
    border:none;
    background:none;
    cursor:pointer;
    font-size:18px;
    ">
    👁️
    </button>

    </div>

    <button style="padding:10px;background:#1976d2;color:white;border:none;border-radius:5px">
    Entrar
    </button>

    </form>

    <div style="margin-top:20px;text-align:center">

    <a href="/registro">
        <button style="
            padding:10px;
            background:#4caf50;
            color:white;
            border:none;
            border-radius:5px;
            width:100%;
            cursor:pointer;
        ">
            ➕ Crear cuenta
        </button>
    </a>

    </div>
    <script>
    function togglePassword() {
        let campo = document.getElementById("password");

        if (campo.type === "password") {
            campo.type = "text";
        } else {
            campo.type = "password";
        }
    }
    </script>

    </div>
    """

    email = request.form["email"]
    password = request.form.get("password", "")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM organizadores WHERE email = %s", (email,))
    org = cursor.fetchone()

    # ---------------------------
    # ❌ SI NO EXISTE
    # ---------------------------
    if not org:
        return """
        <h2>❌ Email no registrado</h2>
        <a href="/registro">Crear cuenta</a>
        """

    # ---------------------------
    # ❌ PASSWORD INCORRECTA
    # ---------------------------
    if org["password"] != password:
        return """
        <h2>❌ Email o contraseña incorrectos</h2>
        <a href="/login">Volver</a>
        """

    # ---------------------------
    # ✅ LOGIN OK
    # ---------------------------
    
    session["organizador_id"] = org["id"]

    cursor.close()
    conn.close()

    return """
    <script>
    window.location.href="/organizador"
    </script>
    """

        
        
@app.route("/registro", methods=["GET", "POST"])
def registro():

    if request.method == "GET":
        return """
        <div style="max-width:400px;margin:80px auto;font-family:Arial">

        <h2 style="text-align:center">📝 Crear cuenta</h2>

        <form method="POST" style="display:flex;flex-direction:column;gap:10px">

        <input type="text" name="nombre" placeholder="Nombre" required style="padding:10px">

        <input type="email" name="email" placeholder="Email" required style="padding:10px">

        <input type="password" name="password" placeholder="Password" required style="padding:10px">

        <input type="text" name="telefono" placeholder="Teléfono" style="padding:10px">

        <input type="text" name="contacto" placeholder="Contacto (Responsable)" style="padding:10px">

        <button style="padding:10px;background:#4caf50;color:white;border:none;border-radius:5px">
        Crear cuenta
        </button>

        </form>

        </div>
        """
    contacto = request.form.get("contacto")
    nombre = request.form["nombre"]
    email = request.form["email"]
    password = request.form["password"]
    telefono = request.form.get("telefono")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # verificar si ya existe
    cursor.execute("SELECT id FROM organizadores WHERE email = %s", (email,))
    existe = cursor.fetchone()

    if existe:
        return "<h2>❌ Ese email ya está registrado</h2><a href='/login'>Volver</a>"

    cursor.execute("""
        INSERT INTO organizadores (nombre, email, password, telefono, contacto)
        VALUES (%s, %s, %s, %s, %s)
    """, (nombre, email, password, telefono, contacto))

    conn.commit()
    organizador_id = cursor.lastrowid

    cursor.close()
    conn.close()

    session["organizador_id"] = organizador_id

    return """
    <script>
    window.location.href="/organizador"
    </script>
    """    

@app.route("/evento/<int:evento_id>")
def ver_evento(evento_id):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    origen = request.args.get("utm_source")

    if origen:
        session["utm_source"] = origen

    origen = session.get("utm_source", "directo")

    cursor.execute("""
    INSERT INTO visitas_evento
    (evento_id, origen, ip)
    VALUES (%s, %s, %s)
    """, (
        evento_id,
        origen,
        request.remote_addr
    ))

    conn.commit()

    cursor.execute("""

        SELECT 
            e.*,
            o.nombre AS organizador
        FROM eventos e
        LEFT JOIN organizadores o
            ON e.organizador_id = o.id
        WHERE e.id = %s
    """, (evento_id,))

    evento = cursor.fetchone()

    cursor.execute("""
    SELECT
        origen,
        COUNT(*) AS total
    FROM visitas_evento
    WHERE evento_id = %s
    GROUP BY origen
    """, (evento_id,))

    estadisticas_visitas = cursor.fetchall()


    cursor.execute("""
    SELECT
        COUNT(*) AS total
    FROM visitas_evento
    WHERE evento_id = %s
    """, (evento_id,))

    total_visitas = cursor.fetchone()["total"]
    
    cursor.execute("""
    SELECT access_token_mp
    FROM organizadores
    WHERE id = %s
    """, (evento["organizador_id"],))

    mp = cursor.fetchone()
    tiene_mp = bool(mp and mp["access_token_mp"])
    descripcion = evento["descripcion"] if evento["descripcion"] else ""

    boton_pagar = ""

    if tiene_mp:
        boton_pagar = """
        <button onclick="abrirPagar()" style="
        padding:10px 20px;
        background:#ff9800;
        color:white;
        border:none;
        border-radius:8px;
        font-size:14px;
        cursor:pointer;
        ">
        💳 Pagar ahora
        </button>
        """

    imagen = evento["imagen"] if evento["imagen"] else "evento.jpg"

    cursor.execute("""
    SELECT
        id,
        nombre,
        precio,
        es_gratis,
        incluye_remera,
        cupo,
        fecha_inicio_inscripcion,
        fecha_fin_inscripcion
    FROM distancias
    WHERE evento_id = %s
    AND activo = 1
    """,(evento_id,))
    distancias = cursor.fetchall()

      
   
    salida = f"""
    <div style="max-width:1000px;margin:auto;padding:20px">
    """
    salida += f"""
    <div style="
    display:flex;
    gap:20px;
    align-items:stretch;
    flex-wrap:wrap;
    ">

    <div style="flex:1; min-width:300px">
        <img src="/evento_imagen/{imagen}"
        style="
        width:100%;
        height:280px;
        object-fit:cover;
        border-radius:10px;
        ">
    </div>
    """

    if evento.get("latitud") and evento.get("longitud"):
        salida += f"""
        <div style="flex:1">

            <div
            id="mapa_evento"
            style="width:100%;height:320px;border-radius:10px">
            </div>

            <div style="margin-top:10px;text-align:center">

                <a href="https://www.google.com/maps?q={evento['latitud']},{evento['longitud']}"
                target="_blank"
                style="
                display:inline-block;
                padding:10px 15px;
                background:#1976d2;
                color:white;
                border-radius:8px;
                text-decoration:none;
                font-weight:bold
                ">
                📍 Ver en Google Maps
                </a>

            </div>

        </div>
    """
       

    salida += """
    </div>
    """


    salida += f"""
    <h1 style="text-align:center;margin-top:20px">
    {evento['nombre']}
    </h1>

    <div style="display:flex; justify-content:center; gap:20px; margin-top:10px; font-size:18px; flex-wrap:wrap; text-align:center;">

    <div>📅 {evento['fecha'].strftime('%d/%m/%Y')}</div>
    <div>📍 {evento.get('direccion') or evento['lugar']}</div>
    <div>⏰ {evento['hora']}</div>
    <div>👤 Organiza: {evento['organizador']}</div>

    </div>

    <div style="
    text-align:center;
    margin-top:25px;
    display:flex;
    justify-content:center;
    gap:12px;
    flex-wrap:wrap;
    ">

    <a href="/documento_archivo/{evento['reglamento_archivo']}" target="_blank"
    style="
    padding:10px 18px;
    background:#1565c0;
    color:white;
    border-radius:8px;
    text-decoration:none;
    display:{'inline-block' if str(evento.get('reglamento_activo')) == '1' and evento.get('reglamento_archivo') else 'none'};
    ">
    📄 Reglamento
    </a>

    <button onclick="abrirVerificar()" style="
    padding:10px 20px;
    background:#607d8b;
    color:white;
    border:none;
    border-radius:8px;
    font-size:14px;
    cursor:pointer;
    ">
    🔍 Verificar inscripción
    </button>

    <button onclick="abrirDistancias()" style="
    padding:12px 28px;
    background:#2e7d32;
    color:white;
    border:none;
    border-radius:8px;
    font-size:18px;
    cursor:pointer;
    ">
    INSCRIBIRME
    </button>

    {boton_pagar}

    <a href="/documento_archivo/{evento['deslinde_archivo']}" target="_blank"
    style="
    padding:10px 18px;
    background:#ef6c00;
    color:white;
    border-radius:8px;
    text-decoration:none;
    display:{'inline-block' if str(evento.get('deslinde_activo')) == '1' and evento.get('deslinde_archivo') else 'none'};
    ">
    ⚖️ Deslinde
    </a>

    </div>

    <div style="max-width:900px;margin:auto;margin-top:30px">

    <h2>Información del evento</h2>

    <div style="
    background:#f8f8f8;
    padding:20px;
    border-radius:10px;
    line-height:1.6;
    border:1px solid #ddd;
    min-height:120px;
    ">

    {descripcion}

    </div>
    </div>
    """

    
    
    salida += f"""

    <!-- MODAL VERIFICAR -->
    <div id="modalVerificar" style="
    display:none;
    position:fixed;
    top:0;left:0;
    width:100%;
    height:100%;
    background:rgba(0,0,0,0.55);
    justify-content:center;
    align-items:center;
    z-index:9999;
    ">

    <div style="
    background:white;
    padding:30px;
    border-radius:14px;
    width:420px;
    max-width:90%;
    text-align:center;
    ">

    <h2>🔍 Verificar inscripción</h2>

    <form method="POST" action="/evento/{evento_id}/verificar">
    <input type="text" name="dni" placeholder="Ingresá DNI"
    style="width:100%;padding:12px;border:1px solid #ccc;border-radius:8px;">
    <br><br>

    <button style="
    padding:10px 25px;
    background:#607d8b;
    color:white;
    border:none;
    border-radius:8px;
    ">
    Consultar
    </button>
    </form>

    <br>
    <button onclick="cerrarVerificar()">Cerrar</button>

    </div>
    </div>

    <!-- MODAL PAGAR -->
    <div id="modalPagar" style="
    display:none;
    position:fixed;
    top:0;left:0;
    width:100%;
    height:100%;
    background:rgba(0,0,0,0.55);
    justify-content:center;
    align-items:center;
    z-index:9999;
    ">

    <div style="
    background:white;
    padding:30px;
    border-radius:14px;
    width:420px;
    max-width:90%;
    text-align:center;
    ">

    <h2>💳 Pagar inscripción</h2>

    <form method="POST" action="/evento/{evento_id}/pagar">
    <input type="text" name="dni" placeholder="Ingresá DNI"
    style="width:100%;padding:12px;border:1px solid #ccc;border-radius:8px;">
    <br><br>

    <button style="
    padding:10px 25px;
    background:#ff9800;
    color:white;
    border:none;
    border-radius:8px;
    ">
    Continuar
    </button>
    </form>

    <br>
    <button onclick="cerrarPagar()">Cerrar</button>

    </div>
    </div>

    <script>
    function abrirVerificar(){{
    document.getElementById("modalVerificar").style.display="flex";
    }}

    function cerrarVerificar(){{
    document.getElementById("modalVerificar").style.display="none";
    }}

    function abrirPagar(){{
    document.getElementById("modalPagar").style.display="flex";
    }}

    function cerrarPagar(){{
    document.getElementById("modalPagar").style.display="none";
    }}
    </script>

    """

        
    salida += """
    <div style="
        max-width:900px;
        margin:auto;
        margin-top:30px;
        border-radius:12px;
        overflow:hidden;
        border:1px solid #ddd;
        background:white;
        box-shadow:0 4px 8px rgba(0,0,0,0.1);
        position:relative;
    ">
    """
    

        
    salida += "</div>"

    salida += """
    <div id="modalDistancias" style="
    display:none;
    position:fixed;
    top:0;
    left:0;
    width:100%;
    height:100%;
    background:rgba(0,0,0,0.5);
    justify-content:center;
    align-items:center;
    z-index:999;
    ">

    <div style="
    background:white;
    padding:25px;
    border-radius:10px;
    width:400px;
    max-width:90%;
    ">

    <h3>Elegí distancia</h3>
    """

    # calcular inscriptos y disponibles
    cursor.execute("""
        SELECT distancia_id, COUNT(*) as inscriptos
        FROM inscripciones
        WHERE evento_id = %s
        GROUP BY distancia_id
    """, (evento_id,))

    conteo = {row["distancia_id"]: row["inscriptos"] for row in cursor.fetchall()}

    
    for d in distancias:

        hoy = date.today()

        remera = ""

        if d["es_gratis"]:
            precio = "Gratis"
        else:
            base = f"${int(d['precio']):,}".replace(",", ".")
            precio = f"{base} + costo de plataforma"
            remera = "👕 incluye remera" if d["incluye_remera"] else ""

        inicio = d["fecha_inicio_inscripcion"]
        fin = d["fecha_fin_inscripcion"]

        inscripcion_abierta = True

        if inicio and hoy < inicio:
            inscripcion_abierta = False

        if fin and hoy > fin:
            inscripcion_abierta = False

        # 🔥 ESTO FALTABA
        inscriptos = conteo.get(d["id"], 0)
        disponibles = max(d["cupo"] - inscriptos, 0)

        if inscripcion_abierta and disponibles > 0:

            boton = f"""
            <form method="GET" action="/evento/{evento_id}/inscribirse" style="margin:0;">
                <input type="hidden" name="distancia" value="{d['id']}">

                <input type="text"
                    name="cupon"
                    placeholder="Cupón"
                    style="
                    padding:8px;
                    width:110px;
                    border:1px solid #ccc;
                    border-radius:5px;
                    margin-bottom:6px;
                    text-transform:uppercase;
                    ">

                <br>

                <button style="
                    padding:10px 16px;
                    background:#2e7d32;
                    color:white;
                    border:none;
                    border-radius:5px;
                    cursor:pointer;
                ">
                    Inscribirme
                </button>
            </form>
            """

        else:

            boton = """
            <button style="
            padding:10px 16px;
            background:#ccc;
            color:#666;
            border:none;
            border-radius:5px;
            cursor:not-allowed;
            opacity:0.6;
            ">
            Cupo completo
            </button>
            """
        salida += f"""
        <div style="
            display:flex;
            justify-content:space-between;
            align-items:center;
            padding:15px;
            margin-bottom:12px;
            border:1px solid #ddd;
            border-radius:6px;
            background:#fafafa;
        ">

            <div>
                <b>{d['nombre']}</b><br>
                Precio: {precio}<br>
                {remera}
            </div>

            <div>
                {boton}
            </div>

        </div>
        """
    cursor.close()
    conn.close()
    

    salida += """
    <button onclick="cerrarDistancias()" style="
    margin-top:15px;
    padding:8px 12px;
    border:none;
    background:#ccc;
    border-radius:5px;
    cursor:pointer;
    ">
    Cerrar
    </button>

    </div>
    </div>
    """
    
    salida += """
    <script>

    function abrirDistancias(){
    document.getElementById("modalDistancias").style.display="flex";
    }

    function cerrarDistancias(){
    document.getElementById("modalDistancias").style.display="none";
    }

    </script>
    """
    if evento.get("latitud") and evento.get("longitud"):

        salida += """
        <link rel="stylesheet"
        href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>

        <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
        """

        salida += f"""
        <script>

        window.addEventListener("load", function() {{

            const mapa = L.map("mapa_evento").setView(
                [{evento["latitud"]}, {evento["longitud"]}],
                15
            );

            L.tileLayer(
                "https://tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png",
                {{
                    maxZoom:19,
                    attribution:"© OpenStreetMap"
                }}
            ).addTo(mapa);

            L.marker(
                [{evento["latitud"]}, {evento["longitud"]}]
            ).addTo(mapa);

        }});

        </script>
        """
    return layout(salida, menu=False)
@app.route("/evento/<int:evento_id>/recordar_pendientes", methods=["POST"])
def recordar_pendientes(evento_id):

    if "organizador_id" not in session:
        return redirect("/login")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
    SELECT *
    FROM eventos
    WHERE id = %s
    """, (evento_id,))

    evento = cursor.fetchone()

    if not evento:
        conn.close()
        return "Evento no encontrado"

    ultimo = evento.get("ultimo_recordatorio")

    if ultimo:
        diferencia = datetime.now() - ultimo

        if diferencia.days < 7:
            conn.close()

            return f"""
            <script>
            alert('Ya se envió un recordatorio esta semana');
            window.location.href='/evento/{evento_id}/panel';
            </script>
            """

    cursor.execute("""
    SELECT *
    FROM inscripciones
    WHERE evento_id = %s
    AND estado_pago = 'pendiente'
    """, (evento_id,))

    pendientes = cursor.fetchall()

    enviados = 0

    for ins in pendientes:

        if not ins.get("email_contacto"):
            continue

        try:

            
            cuerpo = f'''
            Hola corredor 👋

            Tu inscripción para {evento["nombre"]} actualmente figura como pendiente de pago.

            ⚠️ Si ya realizaste el pago, por favor contactate con el organizador para verificar el estado de tu inscripción ante cualquier posible demora o error de acreditación.

            Si todavía no abonaste, podés ingresar nuevamente al evento para completar la inscripción.

            ¡Te esperamos en la carrera! 🏃🔥
            '''

            print("MAIL A:", ins["email_contacto"])   
            enviar_mail(
                ins["email_contacto"],
                f"Recordatorio de inscripción - {evento['nombre']}",
                cuerpo
            )

            enviados += 1

        except Exception as e:
            print("Error enviando mail:", e)
            

    cursor.execute("""
    UPDATE eventos
    SET ultimo_recordatorio = NOW()
    WHERE id = %s
    """, (evento_id,))

    conn.commit()
    conn.close()

    return f"""
    <script>
    alert('Recordatorios enviados: {enviados}');
    window.location.href='/evento/{evento_id}/panel';
    </script>
    """
@app.route("/eventos")
def listar_eventos():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT id, nombre, fecha, lugar FROM eventos")
    eventos = cursor.fetchall()

    cursor.close()
    conn.close()

    salida = "<h1>Eventos disponibles</h1>"

    for e in eventos:
        salida += f"<p>{e['id']} - {e['nombre']} - {e['fecha']} - {e['lugar']}</p>"

    return salida

def usa_control_stock(evento_id):

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT COUNT(*) AS cantidad
        FROM stock_remeras
        WHERE evento_id = %s
    """, (evento_id,))

    cantidad = cursor.fetchone()["cantidad"]

    cursor.close()
    conn.close()

    return bool(cantidad)

@app.route("/evento/<int:evento_id>/reporte_remeras")
def reporte_remeras(evento_id):

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cantidades = obtener_talles_comprometidos(cursor, evento_id)
    orden_talles = {t: i for i, t in enumerate(
        ("XS", "S", "M", "L", "XL", "XXL", "XXXL")
    )}
    talles = sorted(
        cantidades.items(),
        key=lambda par: (orden_talles.get(par[0], 99), par[0])
    )

    cursor.close()
    conn.close()

    salida = "<h1>Reporte de remeras comprometidas</h1>"

    salida += "<table border='1' cellpadding='8'>"
    salida += "<tr><th>Talle</th><th>Cantidad</th></tr>"

    for talle, cantidad in talles:

        salida += f"""
        <tr>
        <td>{talle}</td>
        <td>{cantidad}</td>
        </tr>
        """

    salida += "</table>"

    return layout(salida)
@app.route("/evento/<int:evento_id>/estadisticas")
def estadisticas_evento(evento_id):

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT COUNT(*) total
        FROM visitas_evento
        WHERE evento_id=%s
    """, (evento_id,))
    total_visitas = cursor.fetchone()["total"]

    cursor.execute("""
        SELECT origen, COUNT(*) total
        FROM visitas_evento
        WHERE evento_id=%s
        GROUP BY origen
        ORDER BY total DESC
    """, (evento_id,))
    visitas = cursor.fetchall()

    cursor.execute("""
        SELECT origen, COUNT(*) total
        FROM inscripciones
        WHERE evento_id=%s
        GROUP BY origen
        ORDER BY total DESC
    """, (evento_id,))
    inscripciones = cursor.fetchall()

    salida = f"""
    <h2>📊 Estadísticas del evento</h2>

    <h3>👀 Visitas totales: {total_visitas}</h3>

    <h3>Visitas por origen</h3>
    """

    for fila in visitas:
        salida += f"{fila['origen']}: {fila['total']}<br>"

    salida += "<br><h3>Inscriptos por origen</h3>"

    for fila in inscripciones:
        salida += f"{fila['origen']}: {fila['total']}<br>"

    conn.close()

    return layout(salida, evento_id=evento_id)



@app.route("/evento/<int:evento_id>/inscribirse", methods=["GET", "POST"])
def inscribirse(evento_id):
    distancia_id = request.args.get("distancia")
    cupon = request.args.get("cupon", "").strip().upper()
    descuento_cupon = 0

    if not distancia_id:
        return "Distancia no especificada"
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
    SELECT cupo, incluye_remera,
    (SELECT COUNT(*) FROM inscripciones
    WHERE distancia_id=%s AND evento_id=%s) AS inscriptos
    FROM distancias
    WHERE id=%s
    AND evento_id=%s
    AND activo=1
    """, (distancia_id, evento_id, distancia_id, evento_id))

    datos = cursor.fetchone()

    cursor.close()
    conn.close()

    if not datos:
        return "Esta distancia no está disponible para inscripciones.", 404

    if datos["inscriptos"] >= datos["cupo"]:
        return f"""
        <h2>Inscripciones completas</h2>
        <p>Esta distancia ya no tiene lugares disponibles.</p>

        <a href="/evento/{evento_id}">
            <button>Volver al evento</button>
        </a>
        """
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM eventos WHERE id = %s", (evento_id,))
    evento = cursor.fetchone()

    nombre_evento = evento["nombre"] if evento else f"Evento {evento_id}"

    if request.method == "GET":
        return f"""
        <div style="max-width:400px;margin:80px auto;font-family:Arial;text-align:center">

        <h2 style="margin-bottom:10px">🏁 Inscribite</h2>

        <div style="color:#555;margin-bottom:25px">
        Evento: <b>{nombre_evento}</b>
        </div>

        <form method="POST" style="display:flex;flex-direction:column;gap:15px">
        <input type="hidden" name="distancia_id" value="{distancia_id}">

        <input type="hidden" name="cupon" value="{cupon}">

        <input type="text" name="dni" placeholder="Ingresá tu DNI"
        maxlength="8"
        oninput="this.value=this.value.replace(/[^0-9]/g,'')"
        style="
        padding:12px;
        font-size:16px;
        border-radius:6px;
        border:1px solid #ccc;
        text-align:center;
        "
        required>

        <button type="submit" name="accion" value="buscar"
        style="
        padding:12px;
        font-size:16px;
        background:#2e7d32;
        color:white;
        border:none;
        border-radius:6px;
        cursor:pointer;
        ">
        Continuar inscripción
        </button>

        </form>

        <div style="margin-top:20px;color:#777;font-size:13px">
        Ingresá tu DNI para buscar o crear tu registro
        </div>

        </div>
        """
           
    accion = request.form.get("accion")

    # --------------------------------------
    # BUSCAR DNI
    # --------------------------------------
    if accion == "buscar":

        dni = request.form["dni"].replace(".", "").replace(" ", "")

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT * FROM personas WHERE dni = %s", (dni,))
        persona = cursor.fetchone()

        # si no existe persona, crear estructura vacía
        if not persona:
            persona = {
                "id": "",
                "dni": dni,
                "nombre": "",
                "apellido": "",
                "email": "",
                "celular": "",
                "fecha_nac": "",
                "genero": "",
                "pais_id": None,
                "provincia_id": None,
                "ciudad": ""
            }
        cursor.execute(
            "SELECT id, nombre FROM distancias WHERE evento_id = %s AND activo = 1",
            (evento_id,)
        )
        distancias = cursor.fetchall()

        cursor.execute("SELECT id, nombre FROM teams WHERE activo = 1 ORDER BY nombre")
        teams = cursor.fetchall()

        cursor.execute("SELECT id, nombre FROM provincias ORDER BY nombre")
        provincias = cursor.fetchall()

        cursor.execute("SELECT id, nombre FROM paises ORDER BY nombre")
        paises = cursor.fetchall()

        # obtener distancia seleccionada
        distancia_id = request.form["distancia_id"]

        cursor.execute("""
        SELECT
            nombre,
            incluye_remera,
            participantes_por_inscripcion
        FROM distancias
        WHERE id = %s
        AND evento_id = %s
        AND activo = 1
        """, (distancia_id, evento_id))

        distancia = cursor.fetchone()

        if not distancia:
            cursor.close()
            conn.close()
            return "Esta distancia no está disponible para inscripciones.", 404

        participantes = distancia.get("participantes_por_inscripcion", 1)
        
        formulario_corredores = ""
        salida = f"""
        <div style="max-width:600px;margin:40px auto;font-family:Arial">

        <h2 style="text-align:center;margin-bottom:10px">🏃 Datos del corredor</h2>

        <div style="text-align:center;color:#555;margin-bottom:25px">
        Distancia: <b>{distancia['nombre']}</b>
        </div>

        <form method="POST" style="display:flex;flex-direction:column;gap:15px">

        <input type="hidden" name="distancia_id" value="{distancia_id}">
        <input type="hidden" name="accion" value="confirmar">
        <input type="hidden" name="persona_id" value="{persona['id']}">
        <input type="hidden" name="cupon" value="{cupon}">

        <h3>Identificación</h3>

        <input type="text" name="dni" value="{dni}" pattern="[0-9]{{7,8}}" maxlength="8" required
        placeholder="DNI"
        style="padding:10px;border:1px solid #ccc;border-radius:6px;">

        <input type="text" name="nombre" value="{persona['nombre']}" placeholder="Nombre"
        style="padding:10px;border:1px solid #ccc;border-radius:6px;">

        <input type="text" name="apellido" value="{persona['apellido']}" placeholder="Apellido"
        style="padding:10px;border:1px solid #ccc;border-radius:6px;">

        <input type="email" name="email" value="{persona['email']}" placeholder="Email" required
        style="padding:10px;border:1px solid #ccc;border-radius:6px;">

        <input type="email" name="email_confirmar" placeholder="Confirmar email" required
        style="padding:10px;border:1px solid #ccc;border-radius:6px;">

        <input type="text" name="celular" value="{persona['celular']}" placeholder="Celular"
        style="padding:10px;border:1px solid #ccc;border-radius:6px;">
        
        Fecha nacimiento<br>
        <input type="date" name="fecha_nacimiento" value="{persona.get('fecha_nac','')}" required
        style="padding:10px;border:1px solid #ccc;border-radius:6px;">

        <input type="number" name="edad" readonly placeholder="Edad"
        style="padding:10px;border:1px solid #ccc;border-radius:6px;">

        <select
            name="genero"
            required
            style="padding:10px;border-radius:6px;">

            <option value="">Seleccionar sexo</option>

            <option value="M"
                {"selected" if persona.get("genero")=="M" else ""}>
                Masculino
            </option>

            <option value="F"
                {"selected" if persona.get("genero")=="F" else ""}>
                Femenino
            </option>

        </select>

        <h3>Ubicación</h3>
        """

        # 🌍 País
        salida += '<select name="pais_id" style="padding:10px;border-radius:6px;">'
        for p in paises:
            selected = "selected" if persona.get("pais_id") == p["id"] else ""
            salida += f"<option value='{p['id']}' {selected}>{p['nombre']}</option>"
        salida += "</select>"

        # 🏙 Provincia
        salida += '<select name="provincia_id" style="padding:10px;border-radius:6px;">'
        for p in provincias:
            selected = "selected" if persona.get("provincia_id") == p["id"] else ""
            salida += f"<option value='{p['id']}' {selected}>{p['nombre']}</option>"
        salida += "</select>"

        salida += f"""
        <input type="text" name="ciudad" value="{persona['ciudad']}" placeholder="Ciudad"
        style="padding:10px;border:1px solid #ccc;border-radius:6px;">

        <input type="text" name="direccion"
        value="{'' if persona.get('direccion') in [None, 'None'] else persona.get('direccion')}"
        placeholder="Dirección"
        style="padding:10px;border:1px solid #ccc;border-radius:6px;">

        <h3>Redes (opcional)</h3>

        <input type="text" name="instagram" placeholder="Instagram"
        style="padding:10px;border:1px solid #ccc;border-radius:6px;">

        <input type="text" name="strava" placeholder="Strava"
        style="padding:10px;border:1px solid #ccc;border-radius:6px;">

        <input type="text" name="facebook" placeholder="Facebook"
        style="padding:10px;border:1px solid #ccc;border-radius:6px;">
        """
        print("FORM:", request.form)

        if participantes > 1:

            salida += """
            <hr style="margin:40px 0">

            <h2>👤 Participante 2</h2>

            <input type="text"
                name="dni2"
                placeholder="DNI"
                maxlength="8"
                pattern="[0-9]{7,8}"
                required
                style="padding:10px;border:1px solid #ccc;border-radius:6px;">

            <input type="text"
                name="nombre2"
                placeholder="Nombre"
                required
                style="padding:10px;border:1px solid #ccc;border-radius:6px;">

            <input type="text"
                name="apellido2"
                placeholder="Apellido"
                required
                style="padding:10px;border:1px solid #ccc;border-radius:6px;">

            Fecha nacimiento<br>

            <input
                type="date"
                id="fecha_nacimiento2"
                name="fecha_nacimiento2"
                required
                style="padding:10px;border:1px solid #ccc;border-radius:6px;">

            Edad<br>

            <input
                type="text"
                id="edad2"
                readonly
                style="
                padding:10px;
                border:1px solid #ccc;
                border-radius:6px;
                background:#eee;">

            <select
                name="genero2"
                required
                style="padding:10px;border-radius:6px;">

                <option value="">Seleccionar sexo</option>
                <option value="M">Masculino</option>
                <option value="F">Femenino</option>

            </select>
            
            <script>

            </script>
            """
        # 👕 Remera
        if str(distancia.get("incluye_remera")) == "1":

            conn = get_db_connection()
            cursor = conn.cursor(dictionary=True)

            cursor.execute("""
                SELECT talle, stock
                FROM stock_remeras
                WHERE evento_id = %s AND activo = 1
                ORDER BY FIELD(talle,'XS','S','M','L','XL','XXL','XXXL'), talle
            """, (evento_id,))
            talles_configurados = cursor.fetchall()
            comprometidos = obtener_talles_comprometidos(cursor, evento_id)
            talles = [
                {"talle": fila["talle"]}
                for fila in talles_configurados
                if comprometidos[fila["talle"].strip().upper()] < fila["stock"]
            ]

            salida += '<h3>Talle de remera</h3>'
            salida += '<select name="talle_remera" required style="padding:10px;border-radius:6px;">'
            salida += '<option value="">Seleccionar</option>'

            for t in talles:
                salida += f"<option value='{t['talle']}'>{t['talle']}</option>"

            salida += '</select>'
        # 👕 Remera participante 2
        if str(distancia.get("incluye_remera")) == "1" and participantes > 1:

            salida += '<h3>Talle de remera participante 2</h3>'
            salida += '<select name="talle_remera2" required style="padding:10px;border-radius:6px;">'
            salida += '<option value="">Seleccionar</option>'

            for t in talles:
                salida += f"<option value='{t['talle']}'>{t['talle']}</option>"

            salida += '</select>'
           
        # -------------------------
        # CAMPOS EXTRA
        # -------------------------

        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
        SELECT *
        FROM distancia_campos
        WHERE distancia_id = %s
        ORDER BY id
        """, (distancia_id,))

        campos_extra = cursor.fetchall()

        if campos_extra:

            salida += "<h3>Campos extra</h3>"

            for campo in campos_extra:

                # TEXTO
                if campo["tipo"] == "texto":

                    salida += f"""
                    {campo['nombre']}<br>

                    <input
                        type="text"
                        name="campo_{campo['id']}"
                        {"required" if campo["obligatorio"] else ""}
                        style="
                        padding:10px;
                        border:1px solid #ccc;
                        border-radius:6px;
                        width:100%;
                        "
                    ><br><br>
                    """

                # SELECT
                elif campo["tipo"] == "select":

                    salida += f"""
                    {campo['nombre']}<br>

                    <select
                        name="campo_{campo['id']}"
                        {"required" if campo["obligatorio"] else ""}
                        style="
                        padding:10px;
                        border-radius:6px;
                        width:100%;
                        "
                    >

                    <option value="">Seleccionar</option>
                    """

                    opciones = campo.get("opciones") or ""

                    for op in opciones.split(","):

                        op = op.strip()

                        salida += f"""
                        <option value="{op}">
                            {op}
                        </option>
                        """

                    salida += "</select><br><br>"
        # 👥 Team
        salida += '<h3>Equipo</h3>'
        salida += '<select name="team_id" style="padding:10px;border-radius:6px;">'
        salida += "<option value=''>-- Sin equipo --</option>"
        for t in teams:
            salida += f"<option value='{t['id']}'>{t['nombre']}</option>"
        salida += "</select>"

        salida += """
        <input type="text" name="team_nuevo" placeholder="O escribir nuevo equipo"
        style="padding:10px;border:1px solid #ccc;border-radius:6px;">

        <br><br>

        <label style="display:block;font-size:14px;color:#333;margin-top:10px;">
       <input type="checkbox"
        id="acepta_terminos"
        name="acepta_terminos"
        value="1"
        style="margin-right:8px;">
        Acepto reglamento, deslinde de responsabilidad y términos del evento
        </label>

        <button type="submit" id="btnConfirmar" disabled
        style="
        margin-top:20px;
        padding:14px;
        background:#2e7d32;
        color:white;
        border:none;
        border-radius:8px;
        font-size:16px;
        cursor:not-allowed;
        opacity:0.6;
        ">
        Confirmar inscripción
        </button>

        <script>
        document.getElementById("acepta_terminos").addEventListener("change", function(){
            let btn = document.getElementById("btnConfirmar");

            if(this.checked){
                btn.disabled = false;
                btn.style.opacity = "1";
                btn.style.cursor = "pointer";
            }else{
                btn.disabled = true;
                btn.style.opacity = "0.6";
                btn.style.cursor = "not-allowed";
            }
        });
        </script>
        """
        import json
        config_edad = json.dumps({"criterio": evento.get("criterio_edad") or INSCRIPCION,
                                  "fecha": str(evento["fecha"])})
        salida += """<script>
        const configEdad = __CONFIG__;
        function edadVista(valor) {
            if (!valor) return "";
            const [y,m,d] = valor.split("-").map(Number);
            const hoy = new Date();
            const ref = configEdad.criterio === "inscripcion"
                ? [hoy.getFullYear(), hoy.getMonth()+1, hoy.getDate()]
                : configEdad.fecha.split("-").map(Number);
            return ref[0]-y-(configEdad.criterio !== "anio_calendario" &&
                (ref[1]<m || (ref[1]===m && ref[2]<d)) ? 1 : 0);
        }
        function actualizarEdadVista() {
            const a = document.querySelector('[name="fecha_nacimiento"]');
            const b = document.querySelector('[name="edad"]');
            const c = document.getElementById("fecha_nacimiento2");
            const d = document.getElementById("edad2");
            if (a && b) b.value = edadVista(a.value);
            if (c && d) d.value = edadVista(c.value);
        }
        document.addEventListener("input", actualizarEdadVista);
        actualizarEdadVista();
        </script>""".replace("__CONFIG__", config_edad)
        cursor.close()
        conn.close()
        return salida

    # --------------------------------------
    # CONFIRMAR INSCRIPCIÓN
    # --------------------------------------
    
    if accion == "confirmar":
    

        if request.form.get("acepta_terminos") != "1":
            return """
        <script>
        alert("Debes aceptar los términos y condiciones.");
        history.back();
        </script>
        """

        
        distancia_id = request.form.get("distancia_id")

        if not distancia_id:
            return "Error: distancia perdida 😅"

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT id
            FROM distancias
            WHERE id = %s
            AND evento_id = %s
            AND activo = 1
        """, (distancia_id, evento_id))

        distancia_valida = cursor.fetchone()

        if not distancia_valida:
            cursor.close()
            conn.close()
            return "Esta distancia no está disponible para inscripciones.", 404
                
        # ------------------------------------
        # VALIDAR CAMPOS OBLIGATORIOS
        # ------------------------------------

        cursor.execute("""
        SELECT id, nombre
        FROM distancia_campos
        WHERE distancia_id = %s
        AND obligatorio = 1
        ORDER BY id
        """, (distancia_id,))

        campos_obligatorios = cursor.fetchall()

        for campo in campos_obligatorios:

            valor = (request.form.get(f"campo_{campo['id']}") or "").strip()

            if not valor:
                return f"""
                <script>
                alert("Debe completar el campo: {campo['nombre']}");
                history.back();
                </script>
                """

        # ------------------------------------

        genero = request.form.get("genero", "").strip()

        if genero not in ("M", "F"):
            return """
            <script>
            alert("Debe seleccionar el sexo del corredor.");
            history.back();
            </script>
            """

        fecha_nac = request.form.get("fecha_nacimiento")

        fecha_nac = datetime.strptime(fecha_nac, "%Y-%m-%d").date()

        cursor.execute("SELECT * FROM eventos WHERE id=%s", (evento_id,))
        evento_edad = cursor.fetchone()
        edad = calcular_edad(fecha_nac, evento_edad.get("criterio_edad") or INSCRIPCION,
                             fecha_evento=evento_edad["fecha"])

        # 🔥 traer limites de edad
        

        cursor.execute("""
        SELECT edad_min, edad_max, validar_edad
        FROM distancias
        WHERE id = %s
        """, (distancia_id,))

        dist = cursor.fetchone()

        if not dist:
            cursor.close()
            conn.close()
            return "Error: distancia no encontrada"

        if dist.get("validar_edad"):

            edad_min = dist.get("edad_min")
            edad_max = dist.get("edad_max")

            if edad_min is not None and not dentro_de_limites(edad, minimo=edad_min):
                cursor.close()
                conn.close()
                return f"""
                <div style="
                    max-width:420px;
                    margin:60px auto;
                    padding:25px;
                    border-radius:14px;
                    background:linear-gradient(135deg,#fff,#ffecec);
                    border:1px solid #ffb3b3;
                    text-align:center;
                    font-family:Arial;
                    box-shadow:0 10px 25px rgba(0,0,0,0.1);
                ">
                    <h2 style="color:#d32f2f;">🚫 Ups… no podés inscribirte</h2>

                    <p style="font-size:15px;color:#444;">
                        Esta distancia es para mayores de <b>{edad_min} años</b>.
                    </p>

                    <br>

                    <button onclick="window.history.back()" style="
                        padding:10px 20px;
                        border:none;
                        border-radius:8px;
                        background:#1976d2;
                        color:white;
                        font-weight:bold;
                        cursor:pointer;
                    ">
                        ← Volver
                    </button>
                </div>
                """

            if edad_max is not None and not dentro_de_limites(edad, maximo=edad_max):
                cursor.close()
                conn.close()
                return f"""
                <div style="
                    max-width:420px;
                    margin:60px auto;
                    padding:25px;
                    border-radius:14px;
                    background:linear-gradient(135deg,#fff,#ffecec);
                    border:1px solid #ffb3b3;
                    text-align:center;
                    font-family:Arial;
                    box-shadow:0 10px 25px rgba(0,0,0,0.1);
                ">
                    <h2 style="color:#d32f2f;">🚫 Ups… no podés inscribirte</h2>

                    <p style="font-size:15px;color:#444;">
                        Esta distancia es hasta <b>{edad_max} años</b>.
                    </p>

                    <br>

                    <button onclick="window.history.back()" style="
                        padding:10px 20px;
                        border:none;
                        border-radius:8px;
                        background:#1976d2;
                        color:white;
                        font-weight:bold;
                        cursor:pointer;
                    ">
                        ← Volver
                    </button>
                </div>
                """

        
               
        persona_id = request.form["persona_id"]
        dni = request.form["dni"]

        import re

        dni = re.sub(r"\D", "", dni)  # deja solo números

        if len(dni) < 7 or len(dni) > 8:
            cursor.close()
            conn.close()
            return "<h2>DNI inválido (máximo 8 números)</h2>"
        nombre = request.form["nombre"]
        apellido = request.form["apellido"]
        email = request.form["email"]
        celular = request.form["celular"]

        # Participante 2
        dni2 = request.form.get("dni2", "").strip()
        nombre2 = request.form.get("nombre2", "").strip()
        apellido2 = request.form.get("apellido2", "").strip()
        fecha_nacimiento2 = request.form.get("fecha_nacimiento2", "").strip()
        if dni2 and fecha_nacimiento2:
            try:
                edad_segundo = calcular_edad(fecha_nacimiento2,
                    evento_edad.get("criterio_edad") or INSCRIPCION, fecha_evento=evento_edad["fecha"])
            except ValueError:
                cursor.close()
                conn.close()
                return "<h2>La fecha de nacimiento del segundo corredor no es válida.</h2>", 400
            cursor.execute("SELECT validar_edad, edad_min, edad_max FROM distancias WHERE id=%s", (distancia_id,))
            limites = cursor.fetchone()
            if limites["validar_edad"] and validar_edades_participantes(
                [fecha_nacimiento2], evento_edad.get("criterio_edad") or INSCRIPCION,
                evento_edad["fecha"], limites["edad_min"], limites["edad_max"]
            ):
                cursor.close()
                conn.close()
                return "<h2>El segundo corredor no cumple los límites de edad de la distancia.</h2>", 400
        genero2 = request.form.get("genero2", "").strip().upper()
        talle_remera2 = request.form.get("talle_remera2", "").strip()

        print("================================")
        print("DNI2:", dni2)
        print("Nombre2:", nombre2)
        print("Apellido2:", apellido2)
        print("Fecha2:", fecha_nacimiento2)
        print("Genero2:", genero2)
        print("================================")

        fecha_nacimiento = request.form.get("fecha_nacimiento", "").strip()
        
        edad_evento = calcular_edad(fecha_nac, INSCRIPCION)

        edad_ingresada = request.form.get("edad", "").strip()

        if not fecha_nacimiento:
            cursor.close()
            conn.close()
            return "<h2>Debe ingresar la fecha de nacimiento.</h2>"

        genero = request.form["genero"]
        genero = genero.strip().upper()

        if genero not in ["M", "F", "X"]:
            genero = ""
        pais_id = request.form["pais_id"]

        provincia_id = request.form["provincia_id"]
        ciudad = request.form["ciudad"]
        direccion = request.form.get("direccion", "").upper()
        instagram = request.form.get("instagram")
        strava = request.form.get("strava")
        facebook = request.form.get("facebook")
        
        team_id = request.form.get("team_id")
        team_nuevo = request.form.get("team_nuevo")

        if team_id == "":
            team_id = None

        talle_remera = request.form.get("talle_remera", "").strip() 
        

       
        cursor.execute("""
        SELECT incluye_remera,
            participantes_por_inscripcion
        FROM distancias
        WHERE id = %s
        """, (distancia_id,))

        datos = cursor.fetchone()
        print(datos)

        incluye_remera = datos["incluye_remera"]
        participantes = datos.get("participantes_por_inscripcion", 1)

        if incluye_remera == 0:
            talle_remera = None
            talle_remera2 = None

        if incluye_remera == 1 and not talle_remera:
            cursor.close()
            conn.close()
            return "<h2>Debe seleccionar talle de remera.</h2>"

        if (
            incluye_remera == 1
            and participantes >= 2
            and not talle_remera2
        ):
            cursor.close()
            conn.close()
            return "<h2>Debe seleccionar el talle de remera del participante 2.</h2>"      

            
        if edad_ingresada:

            if not edad_ingresada.isdigit():
                cursor.close()
                conn.close()
                return "<h2>La edad debe ser un número.</h2>"

            edad_real = date.today().year - int(fecha_nacimiento[:4])

            if abs(int(edad_ingresada) - edad_real) > 1:
                cursor.close()
                conn.close()

                return """
                <script>
                alert("La edad no coincide con la fecha de nacimiento");
                window.history.back();
                </script>
                """

        
    
        
        
        # crear team si es nuevo
        if team_nuevo:
            cursor.execute(
                "SELECT id FROM teams WHERE nombre = %s",
                (team_nuevo.upper(),)
            )

            team = cursor.fetchone()

            if team:
                team_id = team["id"]
            else:
                cursor.execute("""
                    INSERT INTO teams (nombre, activo, organizador_id)
                    VALUES (%s,1,1)
                """, (team_nuevo.upper(),))

                team_id = cursor.lastrowid

        # validar email
        email_confirmar = request.form["email_confirmar"]

        if email != email_confirmar:
            cursor.close()
            conn.close()
            return "<h2>Los emails no coinciden.</h2>"

        # crear persona si no existe
        cursor.execute("SELECT id FROM personas WHERE dni = %s", (dni,))
        persona_existente = cursor.fetchone()

        if not persona_existente:

            cursor.execute("""
            INSERT INTO personas
            (dni, nombre, apellido, email, celular, fecha_nac, genero, pais_id, provincia_id, ciudad, direccion, team_id, instagram, strava, facebook)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """, (
                dni,
                nombre.upper(),
                apellido.upper(),
                email,
                celular,
                fecha_nacimiento,
                genero,
                pais_id,
                provincia_id,
                ciudad.upper(),
                direccion,
                team_id,
                instagram,
                strava,
                facebook
            ))

            persona_id = cursor.lastrowid

        else:
            persona_id = persona_existente["id"]
            cursor.execute("""
            UPDATE personas
            SET nombre=%s,
            apellido=%s,
            email=%s,
            celular=%s,
            fecha_nac=%s,
            genero=%s,
            pais_id=%s,
            provincia_id=%s,
            ciudad=%s,
            direccion=%s,
            team_id=%s,
            instagram=%s,
            strava=%s,
            facebook=%s
            WHERE id=%s
            """,(
            nombre.upper(),
            apellido.upper(),
            email,
            celular,
            fecha_nacimiento,
            genero,
            pais_id,
            provincia_id,
            ciudad.upper(),
            direccion,
            team_id,
            instagram,
            strava,
            facebook,
            persona_id
            ))

        # ==========================
        # PARTICIPANTE 2
        # ==========================
        print("PARTICIPANTES:", participantes, type(participantes))
        print("DNI2:", dni2)
        if participantes > 1 and dni2:

            cursor.execute(
                "SELECT id FROM personas WHERE dni=%s",
                (dni2,)
            )

            persona2 = cursor.fetchone()

            print("PERSONA2:", persona2)

            if not persona2:

                cursor.execute("""
                INSERT INTO personas
                (dni,nombre,apellido,fecha_nac,genero)
                VALUES (%s,%s,%s,%s,%s)
                """,(
                    dni2,
                    nombre2.upper(),
                    apellido2.upper(),
                    fecha_nacimiento2,
                    genero2
                ))

                persona2_id = cursor.lastrowid

            else:

                persona2_id = persona2["id"]

            print("ID PERSONA2:", persona2_id)

        # verificar inscripción previa
        cursor.execute("""
            SELECT id, estado_pago 
            FROM inscripciones
            WHERE evento_id=%s AND persona_id=%s
        """, (evento_id, persona_id))

        existe = cursor.fetchone()

        if existe:
            if existe["estado_pago"] in ["pagado", "aprobado"]:
                return "<h2>Ya estás inscripto y pagado en este evento.</h2>"

            if existe["estado_pago"] == "pendiente":
                return """
                <h2>Ya tenés una inscripción pendiente de pago.</h2>
                <p>Revisá tu email o intentá nuevamente más tarde.</p>
                """

       

        if existe:
            cursor.close()
            conn.close()
            return "<h2>Ya estás inscripto en este evento.</h2>"

        # verificar cupo
        cursor.execute("""
            SELECT cupo,
            (SELECT COUNT(*) FROM inscripciones
            WHERE distancia_id=%s AND evento_id=%s) AS inscriptos
            FROM distancias
            WHERE id=%s
        """, (distancia_id, evento_id, distancia_id))

        datos = cursor.fetchone()

        if datos["inscriptos"] >= datos["cupo"]:
            cursor.close()
            conn.close()
            return "<h2>Esta distancia ya completó el cupo.</h2>"

        # -----------------------------
        # validar fechas de inscripción
        # -----------------------------

        cursor.execute("""
        SELECT fecha_inicio_inscripcion, fecha_fin_inscripcion
        FROM distancias
        WHERE id = %s
        """, (distancia_id,))

        dist = cursor.fetchone()

        hoy = date.today()

        inicio = dist["fecha_inicio_inscripcion"]
        fin = dist["fecha_fin_inscripcion"]

        if inicio and hoy < inicio:
            cursor.close()
            conn.close()
            return layout("<h2>⏳ Las inscripciones aún no comenzaron</h2>")

        if fin and hoy > fin:
            cursor.close()
            conn.close()
            return layout("<h2>❌ Las inscripciones ya están cerradas</h2>")

        cupon = request.form.get("cupon", "").strip().upper()

        cupon_id = None

        
        # -----------------------------
        # insertar inscripción
        # -----------------------------

        if incluye_remera == 1:
            talles_solicitados = [talle_remera]
            if participantes > 1:
                talles_solicitados.append(talle_remera2)

            disponible, motivo = validar_stock_talles(
                cursor, evento_id, talles_solicitados
            )
            if not disponible:
                conn.rollback()
                cursor.close()
                conn.close()
                mensaje = (
                    "Ese talle está desactivado o ya no tiene stock suficiente."
                    if motivo == "agotado"
                    else "Ese talle ya no está disponible."
                )
                return f"""
                <h2>{mensaje}</h2>
                <p>Volvé al formulario y seleccioná talles con stock.</p>
                <button onclick="history.back()">Volver</button>
                """

        if cupon:
            cupon_id, error_cupon = reservar_uso_cupon(
                cursor, evento_id, cupon
            )
            if error_cupon == "agotado":
                conn.rollback()
                cursor.close()
                conn.close()
                return "<h2>Este cupón alcanzó el máximo de usos.</h2>"

        fecha_inscripcion = datetime.now(ZoneInfo("America/Argentina/Buenos_Aires")).strftime("%Y-%m-%d %H:%M:%S")

        origen = session.get("utm_source", "directo")
        print("CUPON:", cupon)
        print("CUPON_ID:", cupon_id)
        cursor.execute("""
        INSERT INTO inscripciones
        (
            evento_id,
            persona_id,
            distancia_id,
            edad_evento,
            email_contacto,
            telefono_contacto,
            estado_pago,
            talle_remera,
            fecha_inscripcion,
            cupon_id,
            origen
        )
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """, (
            evento_id,
            persona_id,
            distancia_id,
            edad_evento,
            email,
            celular,
            "pendiente",
            talle_remera,
            fecha_inscripcion,
            cupon_id,
            origen
        ))
              
        
        inscripcion_id = cursor.lastrowid
        
        # Vincular participante 1 a la inscripción
        cursor.execute("""
        INSERT INTO inscripcion_participantes
        (inscripcion_id, persona_id, orden, talle_remera)
        VALUES (%s,%s,%s,%s)
        """, (
            inscripcion_id,
            persona_id,
            1,
            talle_remera
        ))

        if participantes > 1 and dni2:

            cursor.execute("""
            INSERT INTO inscripcion_participantes
            (inscripcion_id, persona_id, orden, talle_remera)
            VALUES (%s,%s,%s,%s)
            """, (
                inscripcion_id,
                persona2_id,
                2,
                talle_remera2
            ))

        conn.commit()

        # -------------------------
        # GUARDAR CAMPOS EXTRA
        # -------------------------

        cursor.execute("""
        SELECT *
        FROM distancia_campos
        WHERE distancia_id = %s
        ORDER BY id
        """, (distancia_id,))

        campos_extra = cursor.fetchall()

        for campo in campos_extra:

            valor = request.form.get(f"campo_{campo['id']}", "")

            print("CAMPO NUEVO:", campo["nombre"])
            print("VALOR NUEVO:", valor)

            cursor.execute("""
            INSERT INTO inscripcion_respuestas
            (inscripcion_id, campo_id, valor)
            VALUES (%s,%s,%s)
            """, (
                inscripcion_id,
                campo["id"],
                valor
            ))

        numero = f"{evento_id}-{str(inscripcion_id).zfill(8)}"

        cursor.execute(
            "UPDATE inscripciones SET numero_inscripcion=%s WHERE id=%s",
            (numero, inscripcion_id)
        )

        conn.commit()

        # 🔥 obtener precio
        cursor.execute("""
        SELECT precio, es_gratis
        FROM distancias
        WHERE id = %s
        """, (distancia_id,))

        dist = cursor.fetchone()
        precio = dist["precio"]
        es_gratis = dist["es_gratis"]

        descuento_cupon = 0

        if cupon:

            cursor.execute("""
            SELECT descuento
            FROM cupones
            WHERE evento_id = %s
            AND clave = %s
            AND activo = 1
            AND CURDATE() BETWEEN fecha_desde AND fecha_hasta
            LIMIT 1
            """, (evento_id, cupon))

            cup = cursor.fetchone()

            if cup:
                descuento_cupon = int(cup["descuento"])
                precio = float(precio) * (100 - descuento_cupon) / 100

        if es_gratis:

                    cursor.execute("""
                    UPDATE inscripciones
                    SET estado_pago = 'gratis'
                    WHERE id = %s
                    """, (inscripcion_id,))

                    conn.commit()

                    try:
                        cursor.execute(
                            "SELECT imagen, fecha FROM eventos WHERE id=%s",
                            (evento_id,)
                        )

                        ev = cursor.fetchone()

                        imagen_evento = ev["imagen"] if ev["imagen"] else "evento.jpg"
                        fecha_evento = ev["fecha"].strftime("%d/%m/%Y")

                        enviar_confirmacion(
                            email,
                            nombre + " " + apellido,
                            dni,
                            nombre_evento,
                            fecha_evento,
                            "Inscripción gratuita",
                            numero,
                            f"{BASE_URL.rstrip('/')}{url_archivo('eventos', imagen_evento)}"
                        )

                    except Exception as e:
                        print("MAIL GRATIS ERROR:", e)

                    cursor.close()
                    conn.close()

                    return f"""
                    <div style='max-width:420px;margin:60px auto;
                    background:white;padding:30px;border-radius:14px;
                    text-align:center;font-family:Arial;
                    box-shadow:0 10px 25px rgba(0,0,0,.12);'>

                    <h2>✅ Inscripción confirmada</h2>
                    <p>Tu inscripción gratuita fue registrada.</p>
                    <p><b>Número:</b> {numero}</p>

                    </div>
                    """        
        fecha_pago = datetime.now(
            ZoneInfo("America/Argentina/Buenos_Aires")
        ).strftime("%Y-%m-%d %H:%M:%S")

        # 🔥 calcular comisión y total
        precio = float(precio)
        comision = round(precio * 0.03, 2)
        precio_final = round(precio + comision, 2)

        cursor.execute("""
        INSERT INTO pagos (
            inscripcion_id,
            monto,
            comision,
            metodo,
            estado,
            referencia_externa,
            fecha_creacion
        )
        VALUES (%s,%s,%s,%s,%s,%s,%s)
        """, (
            inscripcion_id,
            precio_final,
            comision,
            "mercadopago",
            "pendiente",
            str(inscripcion_id),
            fecha_pago
        ))
        

        conn.commit()

        

        cursor.close()
        conn.close()

        return redirect(f"/pagar_mp/{numero}")
        
                

@app.route("/evento/<int:evento_id>/panel")
def panel_evento(evento_id):
    if "organizador_id" not in session:
        return redirect("/login")

    
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
    UPDATE inscripciones
    SET estado_pago = 'vencido'
    WHERE estado_pago = 'pendiente'
    AND fecha_inscripcion < DATE_SUB(NOW(), INTERVAL 15 DAY)
    """)

    conn.commit()

    
    # -------------------
    # datos del evento
    # -------------------
    cursor.execute("""
    SELECT nombre, fecha, lugar, hora, organizador_id, estado, imagen, publicado, ultimo_recordatorio
    FROM eventos
    WHERE id = %s
    """,(evento_id,))
    evento = cursor.fetchone()

    if not evento or evento["organizador_id"] != session["organizador_id"]:
        return "<h2>No tenés acceso a este evento</h2>"
    
    nombre_evento = evento["nombre"] if evento else "Evento"
    salida = f"""
    <h1>Panel del evento</h1>

    <div style="
    background:#f8f9fa;
    padding:12px;
    border-radius:6px;
    margin-bottom:15px;
    font-size:18px;
    border-left:5px solid #1976d2;
    ">
    🏁 <b>{nombre_evento}</b>
    </div>
    """

    # Cobros confirmados con inscripción vencida: distinguir falta de stock
    # actual de otros motivos sin atribuir automáticamente todos al talle.
    cursor.execute("""
        SELECT
            i.id,
            i.evento_id,
            i.numero_inscripcion,
            p.nombre,
            p.apellido,
            d.incluye_remera
        FROM inscripciones i
        JOIN personas p ON p.id = i.persona_id
        JOIN distancias d ON d.id = i.distancia_id
        WHERE i.evento_id = %s
          AND i.estado_pago = 'vencido'
          AND EXISTS (
              SELECT 1 FROM pagos pay
              WHERE pay.inscripcion_id = i.id
                AND pay.estado IN ('aprobado', 'pagado')
          )
        ORDER BY i.numero_inscripcion
    """, (evento_id,))
    pagos_sin_reserva = cursor.fetchall()
    if pagos_sin_reserva:
        salida += """
        <div style="background:#fff3cd;color:#664d03;border:1px solid #ffecb5;
                    border-radius:8px;padding:14px;margin:12px 0;">
            <b>Inscripciones vencidas con pago confirmado: requieren revisión.</b>
            <div>El pago se conserva. La alerta de remera se muestra solo si la disponibilidad actual es insuficiente.</div>
        """
        for pago in pagos_sin_reserva:
            talles = obtener_talles_inscripcion(cursor, pago["id"])
            disponible = True
            if pago["incluye_remera"]:
                disponible, _ = consultar_stock_talles(
                    cursor, evento_id, talles,
                    excluir_inscripcion_id=pago["id"],
                    permitir_inactivos=contar_seleccionados(talles),
                ) if talles else (False, "sin_configuracion")
            clase_revision = estado_revision_pago(
                True, bool(pago["incluye_remera"]), disponible
            )
            aviso = (
                "Pago aprobado - revisar disponibilidad de remera"
                if clase_revision == "revisar_remera"
                else "Pago aprobado - revisar inscripción"
            )
            nombre_corredor = " ".join(
                p for p in (pago["nombre"], pago["apellido"]) if p
            )
            salida += f"""
            <div>
                <a href="/inscripcion/{pago['numero_inscripcion']}?tab=pago">
                    {pago['numero_inscripcion']} — {nombre_corredor} — {aviso}
                </a>
            </div>
            """
        salida += "</div>"

    
    # -------------------
    # total inscriptos
    # -------------------
    cursor.execute("""
    SELECT COUNT(*) AS total
    FROM inscripciones
    WHERE evento_id = %s
    AND (
        estado_pago <> 'vencido'
        OR EXISTS (
            SELECT 1 FROM pagos pay
            WHERE pay.inscripcion_id = inscripciones.id
              AND pay.estado IN ('aprobado', 'pagado')
        )
    )
    """, (evento_id,))

    total_inscriptos = cursor.fetchone()["total"]

    # -------------------
    # distancias
    # -------------------
    cursor.execute("SELECT DATABASE()")
    print("DB PANEL:", cursor.fetchone())

    cursor.execute("SHOW COLUMNS FROM distancias")
    print("COLUMNAS PANEL:", cursor.fetchall())
    cursor.execute("""
    SELECT 
        d.id,
        d.nombre,
        d.cupo,
        d.precio,
        d.incluye_remera,
        d.es_gratis,
        d.fecha_inicio_inscripcion,
        d.fecha_fin_inscripcion,
        COUNT(i.id) AS inscriptos
    FROM distancias d
    LEFT JOIN inscripciones i 
        ON d.id = i.distancia_id
        AND i.evento_id = %s
    WHERE d.evento_id = %s
    AND d.activo = 1               
    GROUP BY d.id
    ORDER BY d.nombre
    """,(evento_id,evento_id))
    distancias = cursor.fetchall()

    # -------------------
    # 💰 pagos
    # -------------------
    cursor.execute("""
    SELECT 
        (
            SELECT SUM(unico.monto_unico)
            FROM (
                SELECT
                    inscripcion_id,
                    COALESCE(NULLIF(referencia_externa, ''), CONCAT('pago:', id)) AS referencia_unica,
                    MAX(monto) AS monto_unico
                FROM pagos
                WHERE estado IN ('aprobado', 'pagado')
                GROUP BY inscripcion_id,
                         COALESCE(NULLIF(referencia_externa, ''), CONCAT('pago:', id))
            ) unico
            JOIN inscripciones pagada ON pagada.id = unico.inscripcion_id
            WHERE pagada.evento_id = %s
        ) AS cobrado,

        SUM(CASE
            WHEN p.estado = 'pendiente'
            THEN p.monto
            ELSE 0
        END) AS pendiente,

        SUM(CASE
            WHEN p.estado = 'rechazado'
            THEN p.monto
            ELSE 0
        END) AS rechazado
        
    FROM pagos p
    JOIN inscripciones i ON p.inscripcion_id = i.id
    WHERE i.evento_id = %s
    """, (evento_id, evento_id))
    pagos = cursor.fetchone()

    cursor.execute("""
    SELECT SUM(d.precio) as esperado
    FROM inscripciones i
    JOIN distancias d ON d.id = i.distancia_id
    WHERE i.evento_id = %s
    AND d.es_gratis = 0
    """, (evento_id,))
    esperado = cursor.fetchone()["esperado"] or 0

    cobrado = pagos["cobrado"] or 0
    cursor.execute("""
    SELECT COUNT(*) as cantidad
    FROM inscripciones
    WHERE evento_id = %s
    AND estado_pago = 'pendiente'
    """, (evento_id,))

    pendientes_cantidad = cursor.fetchone()["cantidad"]
    pendiente = pendientes_cantidad
    rechazado = pagos["rechazado"] or 0
    total_pendientes = pendientes_cantidad
    cursor.execute("""
    SELECT COUNT(*) as total
    FROM inscripciones
    WHERE evento_id = %s
    AND (
        estado_pago IN ('pagado','aprobado')
        OR EXISTS (
            SELECT 1 FROM pagos pay
            WHERE pay.inscripcion_id = inscripciones.id
              AND pay.estado IN ('aprobado', 'pagado')
        )
    )
    """, (evento_id,))
    total_pagados = cursor.fetchone()["total"]
    if total_inscriptos > 0:
        porcentaje = int((total_pagados / total_inscriptos) * 100)
    else:
        porcentaje = 0

    cursor.close()
    conn.close()

    # -------------------
    # HEADER + CARDS
    # -------------------
    cobrado = cobrado or 0
    salida += f"""
    <div style="display:flex; gap:20px; margin-bottom:20px; flex-wrap:wrap;">

        <div style="background:#1976d2;color:white;padding:20px;border-radius:10px;width:200px;">
            <b>Total inscriptos</b>
            <h2>{total_inscriptos}</h2>
        </div>

        <div style="background:#4caf50;color:white;padding:20px;border-radius:10px;width:200px;">
            <b>Pagados</b>
            <h2>{total_pagados}</h2>
        </div>

        <div style="background:#ff9800;color:white;padding:20px;border-radius:10px;width:200px;">
            <b>Pendientes</b>
            <h2>{total_pendientes}</h2>
        </div>

        <div style="background:#616161;color:white;padding:20px;border-radius:10px;width:200px;">
            <b>💰 Cobrado</b>
            <h2>${"{:,.0f}".format(cobrado).replace(",", ".")}</h2>
        </div>

    </div>
    """

    # -------------------
    # BOTONES
    # -------------------
    
    estado_publicado = evento["publicado"]

    texto_publicar = "🟢 Publicado" if estado_publicado else "⚪ Publicar evento"

    salida += f"""
    <div style="display:flex; gap:5px; margin-bottom:20px">

    <a href="/evento/{evento_id}/toggle_publicado">
        <button class="btn">
        {texto_publicar}
        </button>
    </a>

    <button onclick="copiarLink({evento_id}, '{nombre_evento}')">
    🔗 Copiar link
    </button>

    <a href="/evento/{evento_id}/inscripciones">
        <button class="btn">🔴 Inscripciones</button>
    </a>

    <a href="/evento/{evento_id}/distancias">
        <button class="btn">➕ Nueva competencia</button>
    </a>

    <a href="/evento/{evento_id}/inscriptos">
        <button class="btn">👥 Ver inscriptos</button>
    </a>

    <a href="/evento/{evento_id}/editar">
        <button class="btn">✏️ Editar evento</button>        
    </a>
    </div>
    """

    ultimo = evento.get("ultimo_recordatorio")

    if ultimo:
        texto_recordatorio = f"Último recordatorio: {ultimo}"
    else:
        texto_recordatorio = "Nunca enviado"

    salida += f"""
    <form method="POST" action="/evento/{evento_id}/recordar_pendientes"
    onsubmit="return confirm('Se enviarán recordatorios a todas las inscripciones pendientes. ¿Continuar?')">

    <button style="
    background:transparent;
    border:1px dashed #999;
    color:#777;
    padding:6px 10px;
    border-radius:6px;
    font-size:12px;
    cursor:pointer;
    margin-top:10px;
    ">
    📨 Recordar pendientes
    </button>

    <div style="font-size:11px;color:#888;margin-top:4px;">
    {texto_recordatorio}
    </div>

    </form>
    """

    
    salida += r"""
    <script>
    function copiarLink(evento_id, nombre_evento) {

        const url = window.location.origin + "/evento/" + evento_id;

        const temp = document.createElement("input");
        temp.value = url;
        document.body.appendChild(temp);
        temp.select();
        document.execCommand("copy");
        document.body.removeChild(temp);

        alert("Link copiado:\n" + url);
    }
    </script>
    """
    # -------------------
    # TABLA DISTANCIAS (NO BORRÉ)
    # -------------------
    if len(distancias) == 0:

        salida += "<p>Aún no hay competencias creadas.</p>"

    else:

        salida += "<table border='1' cellpadding='8'>"

        salida += """
        <tr>
            <th>Distancia</th>
            <th>Precio</th>
            <th>Cupo</th>
            <th>Inscriptos</th>
            <th>Disponibles</th>
            <th>%</th>
        </tr>
        """

        for d in distancias:

            disponibles = d["cupo"] - d["inscriptos"]
            porcentaje_d = int((d["inscriptos"] / d["cupo"]) * 100) if d["cupo"] > 0 else 0

            salida += f"""
            <tr>
                <td>
                    {d['nombre']}
                    <a href="/evento/{evento_id}/editar_distancia/{d['id']}" style="margin-left:8px; text-decoration:none;">
                        ✏️
                    </a>
                </td>
                <td>{"Gratis" if d['es_gratis'] else f"${d['precio'] or 0}"}</td>
                <td>{d['cupo']}</td>
                <td>{d['inscriptos']}</td>
                <td>{disponibles}</td>
                <td>{porcentaje_d}%</td>
            </tr>
            """

        salida += "</table>"
    

    organizador_id = session.get("organizador_id")

    cursor = get_db_connection().cursor(dictionary=True)

    conn2 = get_db_connection()
    cursor2 = conn2.cursor(dictionary=True)

    cursor2.execute("""
    SELECT id, nombre
    FROM eventos
    WHERE organizador_id = %s
    """, (organizador_id,))

    eventos = cursor2.fetchall()

    cursor2.close()
    conn2.close()
    return layout(salida, evento_id=evento_id, eventos=eventos)


    return redirect(f"/evento/{evento_id}/panel")    
@app.route("/evento/<int:evento_id>/editar_distancia/<int:distancia_id>", methods=["GET","POST"])
def editar_distancia(evento_id, distancia_id):

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == "GET":

        cursor.execute("""
        SELECT *
        FROM distancias
        WHERE id=%s
        """,(distancia_id,))

        d = cursor.fetchone()

        cursor.close()
        conn.close()

        salida = f"""
        <h1>Editar competencia</h1>

        <form method="POST">

        Nombre<br>
        <input type="text" name="nombre" value="{d['nombre']}"><br><br>

        Cupo<br>
        <input type="number" name="cupo" value="{d['cupo']}"><br><br>

        Precio<br>
        <input type="number" name="precio" value="{d['precio']}"><br><br>

        Inicio inscripción<br>
        <input type="date" name="inicio" value="{d['fecha_inicio_inscripcion'].strftime('%Y-%m-%d') if d['fecha_inicio_inscripcion'] else ''}"<br><br>

        Fin inscripción<br>
        <input type="date" name="fin" value="{d['fecha_fin_inscripcion'].strftime('%Y-%m-%d') if d['fecha_fin_inscripcion'] else ''}"<br><br>

        <label><b>Incluye remera</b></label><br>
        <select name="remera" style="margin-bottom:15px;">
            <option value="0" {"selected" if d['incluye_remera']==0 else ""}>No</option>
            <option value="1" {"selected" if d['incluye_remera']==1 else ""}>Sí</option>
        </select>

        <br>

        <label><b>Es gratis</b></label><br>
        <select name="gratis">
            <option value="0" {"selected" if d['es_gratis']==0 else ""}>No</option>
            <option value="1" {"selected" if d['es_gratis']==1 else ""}>Sí</option>
        </select>
        <br>
        <br><br>

        <label><b>Validar edad</b></label><br>
        <input type="checkbox" name="validar_edad" value="1"
        {"checked" if d.get("validar_edad") else ""}>

        <br><br>

        Edad mínima<br>
        <input type="number" name="edad_min" value="{d.get('edad_min') or ''}"><br><br>

        Edad máxima<br>
        <input type="number" name="edad_max" value="{d.get('edad_max') or ''}"><br><br>

        Cantidad de participantes<br>

        <select name="participantes_por_inscripcion">
            <option value="1"
                {"selected" if d.get("participantes_por_inscripcion",1)==1 else ""}>
                Individual
            </option>

            <option value="2"
                {"selected" if d.get("participantes_por_inscripcion",1)==2 else ""}>
                Pareja
            </option>
        </select>

        <br><br>
                <br>
                <button type="submit">Guardar</button>

                </form>
                """

        return layout(salida)

    # POST

    nombre = request.form["nombre"]
    cupo = request.form["cupo"]
    precio = request.form["precio"]
    inicio = request.form["inicio"]
    fin = request.form["fin"]
    remera = request.form["remera"]
    gratis = request.form["gratis"]
    validar_edad = request.form.get("validar_edad")
    edad_min = request.form.get("edad_min")
    edad_max = request.form.get("edad_max")

    participantes_por_inscripcion = request.form.get(
    "participantes_por_inscripcion", 1
)

    validar_edad = 1 if validar_edad else 0

    if not validar_edad:
        edad_min = None
        edad_max = None

    cursor.execute("""
    UPDATE distancias
    SET nombre=%s,
        cupo=%s,
        precio=%s,
        fecha_inicio_inscripcion=%s,
        fecha_fin_inscripcion=%s,
        incluye_remera=%s,
        es_gratis=%s,
        validar_edad=%s,
        edad_min=%s,
        edad_max=%s,
        participantes_por_inscripcion=%s
    WHERE id=%s
    """,(
        nombre,
        cupo,
        precio,
        inicio,
        fin,
        remera,
        gratis,
        validar_edad,
        edad_min,
        edad_max,
        participantes_por_inscripcion,
        distancia_id
    ))

    conn.commit()

    cursor.close()
    conn.close()

    return f"""
    <script>
    window.location.href="/evento/{evento_id}/panel"
    </script>
    """

@app.route("/evento/<int:evento_id>/eliminar_distancia/<int:distancia_id>")
def eliminar_distancia(evento_id, distancia_id):

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # verificar si hay inscriptos
    cursor.execute("""
    SELECT COUNT(*) AS total
    FROM inscripciones
    WHERE distancia_id=%s
    """,(distancia_id,))
    inscriptos = cursor.fetchone()["total"]

    
    # 💰 total recaudado
    cursor.execute("""
    SELECT SUM(p.monto) as total
    FROM pagos p
    JOIN inscripciones i ON p.inscripcion_id = i.id
    WHERE i.evento_id = %s
    AND p.estado = 'aprobado'
    """, (evento_id,))
    recaudado = cursor.fetchone()["total"] or 0

    if inscriptos > 0 or recaudado > 0:
    

        cursor.close()
        conn.close()

        return f"""
        <script>
        alert("No se puede eliminar porque tiene inscriptos.");
        window.location.href="/evento/{evento_id}/panel"
        </script>
        """

    # eliminar distancia
    cursor.execute(
        "DELETE FROM distancias WHERE id=%s",
        (distancia_id,)
    )

    conn.commit()

    cursor.close()
    conn.close()

    return f"""
    <script>
    window.location.href="/evento/{evento_id}/panel"
    </script>
    """


    return layout(salida)

@app.route("/organizador/editar_evento/<int:evento_id>", methods=["GET", "POST"])
def editar_evento(evento_id):

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # traer evento actual
    cursor.execute("SELECT * FROM eventos WHERE id = %s", (evento_id,))
    evento = cursor.fetchone()

    if request.method == "POST":

        nombre = request.form["nombre"]
        fecha = request.form["fecha"]
        criterio = criterio_formulario(request.form.get("criterio_edad") or evento.get("criterio_edad") or INSCRIPCION)
        tiene_columna = columna_disponible(cursor)
        if criterio != INSCRIPCION and not tiene_columna:
            cursor.close()
            conn.close()
            return "Aplicá la migración de criterio de edad.", 400
        if advertencia_cambio(cursor, evento_id, evento, fecha, criterio) and not request.form.get("confirmar_edad"):
            cursor.close()
            conn.close()
            return "Confirmá el cambio de fecha o criterio. " + AVISO_CAMBIO, 400
        hora_form = request.form.get("hora")
        hora = hora_form if hora_form else evento.get("hora")
        lugar = request.form["lugar"]
        provincia = request.form["provincia"]
        direccion = request.form["direccion"]
        latitud = request.form.get("latitud")
        longitud = request.form.get("longitud")

        latitud = float(latitud) if latitud else None
        longitud = float(longitud) if longitud else None

        cursor.execute("""
            UPDATE eventos
            SET nombre=%s, fecha=%s, hora=%s,
                lugar=%s, provincia=%s,
                direccion=%s, latitud=%s, longitud=%s
            WHERE id=%s
        """, (nombre, fecha, hora, lugar, provincia,
              direccion, latitud, longitud, evento_id))

        if tiene_columna:
            cursor.execute("UPDATE eventos SET criterio_edad=%s WHERE id=%s", (criterio, evento_id))
        conn.commit()
        conn.close()

        return redirect(f"/evento/{evento_id}")

    conn.close()

    return render_template("editar_evento.html", evento=evento, criterios=CRITERIOS,
                           actual=evento.get("criterio_edad") or INSCRIPCION)

@app.route("/evento/<int:evento_id>/toggle_publicado")
def toggle_publicado(evento_id):

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE eventos
        SET publicado = NOT publicado
        WHERE id = %s
    """, (evento_id,))

    conn.commit()
    cursor.close()
    conn.close()

    return f"""
    <script>
    window.location.href="/evento/{evento_id}/panel"
    </script>
    """

@app.route("/preview-mail")
def preview_mail():
    numero = "5-000154"
    qr = generar_qr_base64(numero)
    html = f"""
    <div style="font-family:Arial; max-width:700px; margin:auto; background:#ffffff; border:1px solid #ddd; border-radius:12px; overflow:hidden;">

        <img src="https://via.placeholder.com/700x300.png?text=10K+Berazategui"
             style="width:100%; max-height:320px; object-fit:cover;">

        <div style="padding:30px; text-align:center;">

            <h1 style="color:#2e7d32;">✅ INSCRIPCIÓN CONFIRMADA</h1>

            <h2>10K Berazategui</h2>
            <p>12/07/2026</p>

            <hr>

            <p><b>Corredor:</b> Alejandro Torres</p>
            <p><b>DNI:</b> 23456789</p>
            <p><b>Distancia:</b> 10K</p>

            <div style="margin:30px auto; text-align:center;">
                <img src="data:image/png;base64,{qr}" width="220" style="display:block; margin:auto;">
            </div>

            <p style="font-size:22px;"><b>N° 5-000154</b></p>

        </div>
    </div>
    """

    return html    
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
