import streamlit as st
import psycopg2
from psycopg2.extras import RealDictCursor
import ollama
import json
import decimal

# Configuración de tu PostgreSQL local en CachyOS
DB_PARAMS = {
    "host": "0000.0.0.0",#your host 
    "port": 0000, #your port
    "database": "your database name",
    "user": "your username",
    "password": "your password"
}

def obtener_conexion():
    return psycopg2.connect(**DB_PARAMS, cursor_factory=RealDictCursor)

def serializador_logistica(obj):
    if isinstance(obj, decimal.Decimal):
        return float(obj)
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")

def mostrar_ayuda():
    """Retorna la guía de funciones e instrucciones del sistema"""
    return (
        "**🤖 GUÍA DE FUNCIONES DEL ASISTENTE LOGÍSTICO TRANSACCIONAL**\n\n"
        "Estoy diseñado para interactuar con el ERP mediante lenguaje natural.\n\n"
        "📋 **OPERACIONES DISPONIBLES:**\n"
        "1. 📊 **Consultar Stocks**: Pregúntame saldos, almacenes o disponibilidad.\n"
        "   ↳ *Ejemplo: '¿Cuánto nos queda de Planchas?' o 'Ver stock de MAT-001'*\n"
        "2. 📥 **Registrar Entradas**: Inicia la recepción física de mercancía.\n"
        "   ↳ *Ejemplo: Escribe la palabra 'entrada', 'recibir' o 'albaran'*\n\n"
        "⚡ **ACCESOS RÁPIDOS Y COMANDOS:**\n"
        "• **Menús guiados**: Selecciona opciones tecleando solo el ID de dos dígitos (ej: 01, 02).\n"
        "• **'ayuda' / 'help'**: Muestra este panel de instrucciones en cualquier momento.\n"
        "• **'cancelar'**: Aborta cualquier flujo de entrada activo y vuelve al inicio."
    )

# --- INICIALIZACIÓN DE ESTADOS DE STREAMLIT ---
# Esto reemplaza a las variables globales de tu script original
if 'ESTADO_ACTUAL' not in st.session_state:
    st.session_state.ESTADO_ACTUAL = 'NORMAL'
if 'DATOS_TRANSACCION' not in st.session_state:
    st.session_state.DATOS_TRANSACCION = {}
if 'historial' not in st.session_state:
    st.session_state.historial = [
        {"role": "assistant", "content": mostrar_ayuda()}
    ]

# --- FUNCIONES DE BASE DE DATOS Y FLUJO ---

def consultar_stock_llm(texto_usuario):
    """Modo lectura: Consulta de stock general"""
    prompt_extraccion = f"""
    Analyze the user request. If they are asking about the stock, inventory, availability, or checking a specific item, extract the item name or SKU code.
    If they are asking a generic question, respond with "GENERIC".
    Respond ONLY with a JSON object with the key "material".
    
    User request: "{texto_usuario}"
    JSON Response:"""
    
    try:
        res = ollama.generate(model='erp-logistica', prompt=prompt_extraccion, options={'temperature': 0.0})
        respuesta_json = res['response'].strip()
        
        if "```json" in respuesta_json: 
            respuesta_json = respuesta_json.split("```json")[1].split("```")[0].strip()
        elif "```" in respuesta_json: 
            respuesta_json = respuesta_json.split("```")[1].split("```")[0].strip()
            
        data = json.loads(respuesta_json)
        valor_extraido = data.get('material', '')
        
        if valor_extraido == "GENERIC" or len(valor_extraido) < 2:
            res_conversacional = ollama.generate(
                model='erp-logistica', 
                prompt=f"El usuario dice: '{texto_usuario}'. Respóndele recordando que eres el asistente logístico del ERP y que para consultar stock debe indicarte el producto, o escribir 'entrada' para registrar mercancía."
            )
            return res_conversacional['response']
            
        busqueda = f"%{valor_extraido}%"
        
        conn = obtener_conexion()
        with conn.cursor() as cur:
            query = """
                SELECT m.nombre, m.codigo_sku, a.nombre as almacen, s.stock_actual, m.unidad_medida
                FROM stocks_almacen s
                JOIN materiales m ON s.material_id = m.material_id
                JOIN almacenes a ON s.almacen_id = a.almacen_id
                WHERE m.nombre ILIKE %s OR m.codigo_sku ILIKE %s;
            """
            cur.execute(query, (busqueda, busqueda))
            resultados = cur.fetchall()
        conn.close()
        
        if not resultados:
            return f"No encontré stock registrado para '{valor_extraido}'."
        
        json_convertido = json.dumps(resultados, default=serializador_logistica)
        contexto = f"Database Stock Result: {json_convertido}. Rewrite this naturally in Spanish. Mention warehouse and quantities."
        res_final = ollama.generate(model='erp-logistica', prompt=contexto)
        return res_final['response']
        
    except Exception as e:
        return f"Error al consultar el stock: {str(e)}"

def solicitar_almacen():
    conn = obtener_conexion()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT almacen_id, nombre FROM almacenes ORDER BY almacen_id;")
            almacenes = cur.fetchall()
            
        if not almacenes:
            st.session_state.ESTADO_ACTUAL = 'NORMAL'
            return "❌ No hay almacenes configurados en el sistema. Operación cancelada."
            
        st.session_state.DATOS_TRANSACCION['mapa_almacenes'] = {}
        lista_str = ""
        for idx, a in enumerate(almacenes, 1):
            id_formateado = f"{idx:02d}"
            st.session_state.DATOS_TRANSACCION['mapa_almacenes'][id_formateado] = a
            lista_str += f"**{id_formateado}**. {a['nombre']}\n"
            
        st.session_state.ESTADO_ACTUAL = 'ESPERANDO_ALMACEN'
        return f"✅ ¡Casi listo! ¿En qué **almacén** se va a ubicar esta mercancía?\n\n{lista_str}\n(Escribe el ID numérico, ej: 01 o 02):"
    except Exception as e:
        return f"❌ Error al consultar almacenes: {str(e)}"
    finally:
        conn.close()

def verificar_campos_faltantes():
    if not st.session_state.DATOS_TRANSACCION.get('cantidad_temp') or str(st.session_state.DATOS_TRANSACCION['cantidad_temp']).lower() == 'none':
        st.session_state.ESTADO_ACTUAL = 'ESPERANDO_CANTIDAD'
        nombre_mat = st.session_state.DATOS_TRANSACCION['material_actual']['nombre']
        return f"✅ Material **{nombre_mat}** seleccionado.\n¿Me indicas la **cantidad** numérica que llegó?"
    else:
        return solicitar_almacen()

def guardar_entrada_db():
    conn = obtener_conexion()
    try:
        with conn.cursor() as cur:
            mat = st.session_state.DATOS_TRANSACCION['material_actual']
            cantidad = st.session_state.DATOS_TRANSACCION['cantidad_temp']
            almacen_id = st.session_state.DATOS_TRANSACCION['almacen_actual']['almacen_id']
            almacen_nombre = st.session_state.DATOS_TRANSACCION['almacen_actual']['nombre']
            
            cur.execute("""
                INSERT INTO entradas_cabecera (numero_guia_remision, pedido_id, almacen_destino_id, usuario_receptor)
                VALUES (%s, %s, %s, 'supervisor_almacen') RETURNING entrada_id;
            """, (st.session_state.DATOS_TRANSACCION['numero_guia'], st.session_state.DATOS_TRANSACCION['pedido_id'], almacen_id))
            entrada_id = cur.fetchone()['entrada_id']
            
            cur.execute("""
                INSERT INTO entradas_detalle (entrada_id, material_id, cantidad_ingresada)
                VALUES (%s, %s, %s);
            """, (entrada_id, mat['material_id'], cantidad))
            
            cur.execute("""
                INSERT INTO stocks_almacen (almacen_id, material_id, stock_actual, stock_minimo)
                VALUES (%s, %s, %s, 0.0)
                ON CONFLICT (almacen_id, material_id)
                DO UPDATE SET stock_actual = stocks_almacen.stock_actual + EXCLUDED.stock_actual
                RETURNING stock_actual;
            """, (almacen_id, mat['material_id'], cantidad))
            nuevo_stock = cur.fetchone()['stock_actual']
            
            conn.commit()
            
            msg = (f"✅ **¡Entrada grabada con éxito!**\n"
                   f"- **ID Entrada Interna**: {entrada_id}\n"
                   f"- **Guía/Albarán**: {st.session_state.DATOS_TRANSACCION['numero_guia']}\n"
                   f"- **Material**: {mat['nombre']} ({mat['codigo_sku']})\n"
                   f"- **Cantidad**: {cantidad}\n"
                   f"- **Ubicación Destino**: {almacen_nombre}\n"
                   f"📊 **Stock Total Actualizado en {almacen_nombre}**: {nuevo_stock} unidades.")
            
            st.session_state.ESTADO_ACTUAL = 'NORMAL'
            st.session_state.DATOS_TRANSACCION = {}
            return msg
    except Exception as e:
        return f"❌ Error al grabar en la base de datos: {str(e)}"
    finally:
        conn.close()

def procesar_flujo_entrada(texto_usuario):
    texto_limpio = texto_usuario.strip()
    if texto_limpio.isdigit():
        texto_limpio = texto_limpio.zfill(2)
    
    if st.session_state.ESTADO_ACTUAL == 'ESPERANDO_PEDIDO':
        mapa = st.session_state.DATOS_TRANSACCION.get('mapa_pedidos', {})
        if texto_limpio in mapa:
            pedido = mapa[texto_limpio]
            st.session_state.DATOS_TRANSACCION['pedido_id'] = pedido['pedido_id']
            st.session_state.DATOS_TRANSACCION['numero_pedido'] = pedido['numero_pedido']
            st.session_state.ESTADO_ACTUAL = 'ESPERANDO_GUIA'
            return f"¡Perfecto! Asociado al pedido **{pedido['numero_pedido']}**.\nPor favor, introduce el **Número de Guía de Remisión / Albarán**:"
        else:
            return "❌ ID inválido. Por favor, escribe únicamente un número de la lista (ej: 01, 02)."

    elif st.session_state.ESTADO_ACTUAL == 'ESPERANDO_GUIA':
        st.session_state.DATOS_TRANSACCION['numero_guia'] = texto_usuario.strip()
        st.session_state.ESTADO_ACTUAL = 'ESPERANDO_DATOS_ENTRADA'
        return "✅ Guía registrada. Ahora facilítame los datos en una línea (Ej: 'Llegaron 5 unidades del SKU MAT-002, Lote X')."

    elif st.session_state.ESTADO_ACTUAL == 'ESPERANDO_DATOS_ENTRADA':
        conn = obtener_conexion()
        try:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT m.material_id, m.codigo_sku, m.nombre 
                    FROM pedidos_detalle pd
                    JOIN materiales m ON pd.material_id = m.material_id
                    WHERE pd.pedido_id = %s;
                """, (st.session_state.DATOS_TRANSACCION['pedido_id'],))
                mats_esperados = cur.fetchall()
                
            if not mats_esperados:
                st.session_state.ESTADO_ACTUAL = 'NORMAL'
                return "No hay materiales registrados en las líneas de este pedido. Operación cancelada."

            contexto_materiales = ""
            st.session_state.DATOS_TRANSACCION['mapa_materiales'] = {}
            for idx, m in enumerate(mats_esperados, 1):
                id_formateado = f"{idx:02d}"
                st.session_state.DATOS_TRANSACCION['mapa_materiales'][id_formateado] = m
                contexto_materiales += f"- SKU: {m['codigo_sku']} | Nombre: {m['nombre']}\n"

            prompt_parseo = f"""
            Analyze the user statement in Spanish about an incoming delivery.
            Match the user's text to ONE of the following valid materials expected for this order:
            
            {contexto_materiales}
            
            User text: "{texto_usuario}"
            
            Respond ONLY with a JSON object. No formatting, no markdown, no explanations.
            Use EXACTLY these keys: "codigo_sku" (must match the exact SKU from the list above) and "cantidad" (extract the number).
            If you absolutely cannot find a match in the list, set "codigo_sku" to null.
            """
            
            try:
                res = ollama.generate(model='erp-logistica', prompt=prompt_parseo, options={'temperature': 0.0})
                respuesta_json = res['response'].strip()
                
                if "```json" in respuesta_json: 
                    respuesta_json = respuesta_json.split("```json")[1].split("```")[0].strip()
                elif "```" in respuesta_json: 
                    respuesta_json = respuesta_json.split("```")[1].split("```")[0].strip()
                    
                datos_items = json.loads(respuesta_json)
            except Exception as e:
                print(f"Error parseando JSON del LLM: {e}")
                datos_items = {}

            sku_extraido = datos_items.get('codigo_sku', datos_items.get('sku'))
            if sku_extraido:
                sku_extraido = str(sku_extraido).strip().upper()
                
            cantidad_extraida = datos_items.get('cantidad', datos_items.get('unidades'))
            try:
                st.session_state.DATOS_TRANSACCION['cantidad_temp'] = float(cantidad_extraida) if cantidad_extraida is not None else None
            except (ValueError, TypeError):
                st.session_state.DATOS_TRANSACCION['cantidad_temp'] = None

            mat_encontrado = None
            if sku_extraido and sku_extraido not in ['NONE', 'NULL']:
                for m in mats_esperados:
                    if m['codigo_sku'].upper() == sku_extraido:
                        mat_encontrado = m
                        break

            if mat_encontrado:
                st.session_state.DATOS_TRANSACCION['material_actual'] = mat_encontrado
                return verificar_campos_faltantes()
            else:
                lista_mats = ""
                for id_fmt, m in st.session_state.DATOS_TRANSACCION['mapa_materiales'].items():
                    lista_mats += f"**{id_fmt}**. {m['codigo_sku']} - {m['nombre']}\n"
                
                st.session_state.ESTADO_ACTUAL = 'ESPERANDO_SELECCION_MATERIAL'
                return f"⚠️ No logré identificar con exactitud el artículo en tu frase. En este pedido se esperan:\n\n{lista_mats}\nPor favor, responde solo con el **ID (ej: 01)** del material ingresado:"

        finally:
            conn.close()
        
    elif st.session_state.ESTADO_ACTUAL == 'ESPERANDO_SELECCION_MATERIAL':
        mapa = st.session_state.DATOS_TRANSACCION.get('mapa_materiales', {})
        if texto_limpio in mapa:
            st.session_state.DATOS_TRANSACCION['material_actual'] = mapa[texto_limpio]
            return verificar_campos_faltantes()
        else:
            return "❌ ID incorrecto. Por favor, escribe únicamente un número de la lista (ej: 01)."

    elif st.session_state.ESTADO_ACTUAL == 'ESPERANDO_CANTIDAD':
        try:
            st.session_state.DATOS_TRANSACCION['cantidad_temp'] = float(texto_usuario.strip())
            return solicitar_almacen()
        except ValueError:
            return "❌ Por favor, escribe únicamente la cantidad numérica (ej: 150 o 12.5)."

    elif st.session_state.ESTADO_ACTUAL == 'ESPERANDO_ALMACEN':
        mapa = st.session_state.DATOS_TRANSACCION.get('mapa_almacenes', {})
        if texto_limpio in mapa:
            st.session_state.DATOS_TRANSACCION['almacen_actual'] = mapa[texto_limpio]
            return guardar_entrada_db()
        else:
            return "❌ ID incorrecto. Por favor, escribe únicamente un número de la lista de almacenes (ej: 01)."

# --- INTERFAZ VISUAL DE STREAMLIT ---

st.set_page_config(page_title="Asistente ERP Logístico", page_icon="🤖", layout="centered")

st.title("🤖 Asistente Logístico Transaccional")
st.caption("Arquitectura híbrida: LLM local (Ollama) + PostgreSQL + Máquina de Estados Determinista")

# Botón en la barra lateral para reiniciar en cualquier momento
with st.sidebar:
    st.header("⚙️ Controles")
    if st.button("🔄 Reiniciar / Cancelar Flujo"):
        st.session_state.ESTADO_ACTUAL = 'NORMAL'
        st.session_state.DATOS_TRANSACCION = {}
        st.session_state.historial = [{"role": "assistant", "content": "Operación cancelada. Flujo reiniciado."}]
        st.rerun()

# Dibuja el historial de mensajes en la pantalla
for msg in st.session_state.historial:
    with st.chat_message(msg["role"]): 
        st.markdown(msg["content"])

# Captura el input del usuario en la caja de texto inferior
if prompt := st.chat_input("Escribe tu consulta o comando (ej: 'entrada', 'ayuda')..."):
    # Agregar mensaje del usuario al historial
    st.session_state.historial.append({"role": "user", "content": prompt})
    with st.chat_message("user"): 
        st.markdown(prompt)
    
    # Procesar respuesta del Asistente
    with st.chat_message("assistant"):
        with st.spinner("Procesando..."):
            
            # Comandos Rápidos Globales
            if prompt.lower() in ['ayuda', 'help', '?']:
                respuesta = mostrar_ayuda()
            elif prompt.lower() == 'cancelar':
                st.session_state.ESTADO_ACTUAL = 'NORMAL'
                st.session_state.DATOS_TRANSACCION = {}
                respuesta = "Operación cancelada. Volviendo al modo consulta general."
            
            # Flujo Guiado Activo
            elif st.session_state.ESTADO_ACTUAL != 'NORMAL':
                respuesta = procesar_flujo_entrada(prompt)
                
            # Modo Escritura: Iniciar Flujo de Entrada
            elif "entrada" in prompt.lower() or "recibir" in prompt.lower() or "albaran" in prompt.lower():
                conn = obtener_conexion()
                with conn.cursor() as cur:
                    cur.execute("SELECT pedido_id, numero_pedido FROM pedidos_cabecera WHERE estado = 'PENDIENTE';")
                    pedidos_abiertos = cur.fetchall()
                conn.close()
                
                if not pedidos_abiertos:
                    respuesta = "No hay órdenes de compra en estado 'PENDIENTE' registradas en el sistema."
                else:
                    st.session_state.DATOS_TRANSACCION['mapa_pedidos'] = {}
                    lista_str = ""
                    for idx, p in enumerate(pedidos_abiertos, 1):
                        id_formateado = f"{idx:02d}"
                        st.session_state.DATOS_TRANSACCION['mapa_pedidos'][id_formateado] = p
                        lista_str += f"**{id_formateado}**. {p['numero_pedido']}\n"
                    
                    st.session_state.ESTADO_ACTUAL = 'ESPERANDO_PEDIDO'
                    respuesta = f"He detectado las siguientes órdenes pendientes:\n\n{lista_str}\n¿A cuál de ellas corresponde la mercancía? (Escribe el ID, ej: 01):"
                    
            # Modo Lectura: Consulta de Stock
            else:
                respuesta = consultar_stock_llm(prompt)
            
            st.markdown(respuesta)
            st.session_state.historial.append({"role": "assistant", "content": respuesta})