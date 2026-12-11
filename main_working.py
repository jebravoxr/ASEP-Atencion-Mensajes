"""Asistente local de demostración para consultas de ASEP.

Clasifica mensajes y prepara borradores para revisión. No se conecta a WhatsApp,
guarda solo ejemplos anonimizados revisados y no envía respuestas.
"""

import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path

LINKTREE = "https://linktr.ee/asep_peru"
ENLACE_MEMBRESIA = "https://asep.pe/membresia/#quieroserasociado"
ENLACE_AFILIACION = "https://asep.pe/registro/"
CARPETA_DATOS = Path(__file__).with_name("datos_locales")
ARCHIVO_ESPERA = CARPETA_DATOS / "sala_espera.json"
ARCHIVO_APRENDIZAJE = CARPETA_DATOS / "ejemplos_validados.json"

# Las respuestas se muestran como borradores. ASEP debe aprobar el texto antes
# de reutilizarlo con clientes o automatizar su envío.
RESPUESTAS = {
    "afiliacion": {
        "nombre": "Afiliación a ASEP",
        "estado": "PENDIENTE DE APROBACIÓN DE ASEP",
        "enlace": ENLACE_MEMBRESIA,
        "enlace_registro": ENLACE_AFILIACION,
        "texto": (
            "¡Hola! Gracias por escribir a ASEP. Si deseas ser miembro, "
            "puedes conocer más aquí: " + ENLACE_MEMBRESIA + "\n\n"
            "Si ya deseas iniciar tu registro, utiliza este enlace: " + ENLACE_AFILIACION + "\n\n"
            "Si tienes alguna consulta adicional, indícanosla "
            "para que el equipo de ASEP pueda orientarte."
        ),
    },
    "consulta_general": {
        "nombre": "Información y enlaces generales",
        "estado": "PENDIENTE DE APROBACIÓN DE ASEP",
        "enlace": LINKTREE,
        "texto": (
            "¡Hola! Gracias por escribir a ASEP. Puedes encontrar nuestros "
            "enlaces e información general aquí: " + LINKTREE + "\n\n"
            "Si buscas información sobre un tema específico, cuéntanos cuál "
            "para orientarte mejor."
        ),
    },
}

REGLAS = {
    "afiliacion": ("afiliar", "afiliarme", "afiliacion", "asociarme", "ser socio", "hacerme socio", "ser miembro", "membresia", "ser asociado", "ser asociada", "registro"),
    "capacitaciones": ("capacitacion", "capacitaciones", "curso", "taller", "charla", "formacion"),
    "anuncios_difusion": ("anuncio", "anuncios", "publicar", "publicacion", "publicaciones", "difundir", "difusion"),
    "registro_marca": ("registro de marca", "marca", "nombre comercial", "logo", "logotipo", "indecopi"),
    "alianzas_convenios": ("alianza", "convenio", "colaboracion", "colaborar"),
    "auspicios_eventos": ("sponsor", "sponsors", "auspicio", "auspicios", "auspiciar", "patrocinio", "patrocinar"),
    "propuestas_comerciales": ("reunion comercial", "herramienta", "servicio", "propuesta comercial", "ofrecemos", "demo"),
}
CLAVES_GENERAL = ("cositas", "enlaces", "links", "informacion general", "info general")
CLAVES_OFRECIMIENTO = ("ofrecer", "ofrecemos", "oferta de", "brindar", "poner a disposicion")
CLAVES_GRATUIDAD = ("gratuita", "gratuito", "gratis", "voluntariado", "sin costo", "cero costos")
CLAVES_FORMACION = ("capacitacion", "capacitaciones", "taller", "curso", "formacion")
NOMBRES = {
    "afiliacion": "Afiliación a ASEP",
    "capacitaciones": "Capacitaciones",
    "oferta_capacitacion": "Oferta de capacitación gratuita o voluntaria",
    "anuncios_difusion": "Anuncios y difusión",
    "registro_marca": "Registro de marcas",
    "alianzas_convenios": "Alianzas y convenios",
    "auspicios_eventos": "Auspicios y eventos",
    "propuestas_comerciales": "Propuestas comerciales",
    "consulta_general": "Información general",
    "desconocido": "Consulta no identificada",
}


ARCHIVO_WORKFLOW = Path(__file__).with_name("workflow_asep_definitivo.json")
try:
    WORKFLOW_DATA = json.loads(ARCHIVO_WORKFLOW.read_text(encoding="utf-8"))
except (OSError, json.JSONDecodeError) as error:
    raise RuntimeError(
        f"No se pudo cargar {ARCHIVO_WORKFLOW.name}. "
        "Mantén el JSON junto a main_working.py y vuelve a ejecutar."
    ) from error

CASOS_WORKFLOW = WORKFLOW_DATA.get("casos_automaticos", [])
RESPUESTA_HANDOFF = WORKFLOW_DATA.get("acuse_handoff", "Tu consulta requiere revision del equipo de ASEP.")
for caso in CASOS_WORKFLOW:
    clave = f"caso_{caso['numero']:03d}"
    RESPUESTAS[clave] = {
        "nombre": f"Caso {caso['numero']:03d}: {caso['activador']}",
        "estado": "Texto del Workflow ASEP (no se envia desde este programa)",
        "enlace": next(iter(re.findall(r"https?://[^\s]+", caso["respuesta"])), None),
        "texto": caso["respuesta"],
    }
    NOMBRES[clave] = RESPUESTAS[clave]["nombre"]


def normalizar(texto: str) -> str:
    """Normaliza tildes y signos sin cambiar el mensaje original."""
    texto = unicodedata.normalize("NFD", texto.lower())
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", texto).strip()


def contiene_frase(texto: str, frase: str) -> bool:
    """Busca una palabra o frase completa, evitando coincidencias parciales."""
    texto_normalizado = " " + normalizar(texto) + " "
    frase_normalizada = " " + normalizar(frase) + " "
    return frase_normalizada in texto_normalizado


def clasificar(mensaje: str) -> dict:
    texto = normalizar(mensaje)
    if not texto:
        return {"categoria": "desconocido", "motivo": "El mensaje está vacío; requiere revisión humana.", "handoff": True}

    # Si el usuario escribe exactamente un activador del documento, respetamos
    # su respuesta fija, incluso en las preguntas generales de financiamiento.
    exactos = [caso for caso in CASOS_WORKFLOW if normalizar(caso["activador"]) == texto]
    if len(exactos) == 1:
        caso = exactos[0]
        return {"categoria": f"caso_{caso['numero']:03d}", "motivo": f"Activador exacto del caso {caso['numero']:03d}.", "handoff": False, "caso": caso}
    if len(exactos) > 1:
        return {"categoria": "desconocido", "motivo": "El mensaje coincide con varios activadores; requiere revisión humana.", "handoff": True}

    # Casos que requieren criterio o validación humana según la sección HANDOFF
    # del DOCX. Los activadores exactos del documento se resuelven arriba.
    reglas_handoff = {
        "marca o propiedad intelectual": ("registrar marca", "registrar mi marca", "registrar una marca", "registro de marca", "registro mi marca", "oposicion de marca", "defensa de marca", "nombre comercial", "registrar logo", "registrar logotipo", "indecopi", "mi logo"),
        "asesoría personalizada": ("mi caso legal", "mi caso tributario", "mi declaracion de impuestos", "resolver mis impuestos", "revisar mi contrato", "calcular mis impuestos", "asesoria personalizada", "asesoria individual", "asesoria tributaria para mi caso", "necesito asesoria tributaria", "asesoria legal para mi caso", "tengo un problema tributario"),
        "financiamiento personalizado": ("necesito un prestamo", "busco un prestamo", "solicito un credito", "busco financiamiento para mi negocio", "busco inversion para mi negocio", "garantizar mi financiamiento"),
        "alianza o convenio": ("alianza", "convenio", "colaboracion", "coorganizar", "difusion cruzada"),
        "auspicio de evento": ("auspicio", "patrocinio", "sponsor", "ser sponsor"),
        "oferta de servicios": ("ofrezco una capacitacion", "ofrecemos una capacitacion", "voluntariado", "ofrezco mis servicios", "quiero ofrecer"),
        "propuesta comercial": ("demo", "propuesta comercial", "presentar mi producto", "presentar mi servicio", "vender mi software", "soy proveedor"),
        "reclamo o incidente": ("reclamo", "queja", "denuncia", "estafa", "suplantacion", "fraude", "mensaje sospechoso"),
        "gestión de cuenta": ("comprobante de pago", "devolucion", "cancelar mi membresia", "renovar mi membresia", "estado de mi solicitud", "estado de mi afiliacion", "estado de mi caso", "mi solicitud de afiliacion", "no puedo ingresar"),
        "datos personales o documentos": ("eliminar mis datos", "borrar mis datos", "cambiar mis datos", "corregir mis datos", "certificado", "constancia", "carta de membresia"),
        "precio o disponibilidad no verificados": ("cuanto cuesta", "cual es el precio", "hay cupos", "todavia hay vacantes", "fecha exacta", "confirmar disponibilidad"),
        "cita o atención individual": ("agendar una reunion", "solicitar una cita", "quiero una asesoria", "quiero hablar con un mentor"),
        "prensa o vocería": ("entrevista de prensa", "solicitud de prensa", "voceria", "declaracion institucional", "soy periodista", "nota de prensa"),
        "información sensible": ("mi contraseña", "numero de tarjeta", "cuenta bancaria", "numero de cuenta", "documento de identidad", "mi dni", "mi clave bancaria"),
        "situación urgente": ("es urgente", "caso urgente", "emergencia", "necesito ayuda urgente"),
    }
    for motivo, frases in reglas_handoff.items():
        if any(contiene_frase(mensaje, frase) for frase in frases):
            return {"categoria": "desconocido", "motivo": f"HANDOFF: {motivo}.", "handoff": True}

    # Acepta un activador si aparece como frase completa. Los saludos solo se
    # aceptan como mensaje completo para que no tapen una consulta real.
    coincidencias = []
    for caso in CASOS_WORKFLOW:
        if caso.get("seccion", "").upper() == "SALUDOS":
            continue
        if contiene_frase(mensaje, caso["activador"]):
            coincidencias.append(caso)
    if coincidencias:
        mayor = max(len(normalizar(caso["activador"]).split()) for caso in coincidencias)
        mejores = [caso for caso in coincidencias if len(normalizar(caso["activador"]).split()) == mayor]
        if len(mejores) == 1:
            caso = mejores[0]
            return {"categoria": f"caso_{caso['numero']:03d}", "motivo": f"Coincide con el activador del caso {caso['numero']:03d}.", "handoff": False, "caso": caso}
        return {"categoria": "desconocido", "motivo": "La consulta coincide con varios casos; requiere revisión humana.", "handoff": True}

    # Variantes comunes usan una respuesta fija equivalente del documento.
    por_numero = {caso["numero"]: caso for caso in CASOS_WORKFLOW}
    grupos_fallback = {
        31: ("afiliarme", "afiliacion", "como me afilio", "hacerme miembro", "ser miembro", "asociarme", "ser asociado"),
        51: ("capacitacion", "capacitaciones", "academia asep", "formacion para emprendedores"),
        73: ("eventos", "actividades", "webinars", "talleres", "ferias", "networking"),
        81: ("correo de asep", "contactar a asep", "redes sociales", "instagram de asep", "linkedin de asep"),
        11: ("que es asep", "que hace asep", "informacion de asep", "sobre asep"),
        21: ("emprender", "idea de negocio", "empezar un negocio", "iniciar mi negocio"),
        91: ("recursos para emprender", "preguntas frecuentes", "guias para emprendedores"),
        41: ("beneficios de asep", "beneficios de membresia", "beneficios de afiliarme"),
    }
    fallback_matches = []
    for numero, frases in grupos_fallback.items():
        if any(contiene_frase(mensaje, frase) for frase in frases) and numero in por_numero:
            fallback_matches.append(por_numero[numero])
    if len(fallback_matches) == 1:
        caso = fallback_matches[0]
        return {"categoria": f"caso_{caso['numero']:03d}", "motivo": f"Variante clara; usa la respuesta fija del caso {caso['numero']:03d}.", "handoff": False, "caso": caso}

    return {"categoria": "desconocido", "motivo": "No coincide con un activador claro; requiere revisión humana.", "handoff": True}


def mostrar_resultado(mensaje: str) -> dict:
    resultado = clasificar(mensaje)
    categoria = resultado["categoria"]
    print("\n--- Resultado ---")
    print("Categoría:", NOMBRES.get(categoria, categoria))
    print("Motivo:", resultado["motivo"])

    respuesta = RESPUESTAS.get(categoria)
    if respuesta:
        print("Estado:", respuesta["estado"])
        if respuesta.get("enlace"):
            print("Enlace candidato:", respuesta["enlace"])
        print("\nRespuesta fija del workflow (no enviada desde este programa):")
        print(respuesta["texto"])
    else:
        print("Acción: HANDOFF a revisión humana.")
        print("Acuse sugerido:")
        print(RESPUESTA_HANDOFF)
    print("\nEl programa solo muestra un borrador: no envía WhatsApps.\n")
    return resultado


def anonimizar_para_guardar(mensaje: str) -> str:
    """Quita datos de contacto comunes antes de guardar un ejemplo local."""
    texto = re.sub(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b", "[CORREO]", mensaje)
    texto = re.sub(r"https?://\S+|www\.\S+", "[ENLACE]", texto, flags=re.IGNORECASE)
    texto = re.sub(r"(?i)\b(?:mi nombre es|me llamo|te saluda)\s+[\wÁÉÍÓÚÜÑáéíóúüñ'-]+(?:\s+[\wÁÉÍÓÚÜÑáéíóúüñ'-]+){0,2}", "[NOMBRE]", texto)
    texto = re.sub(r"(?<!\d)(?:\+?\d[\d\s().-]{6,}\d)(?!\d)", "[TELÉFONO]", texto)
    return re.sub(r"\s+", " ", texto).strip()


def leer_lista(ruta: Path) -> list:
    if not ruta.exists():
        return []
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        return datos if isinstance(datos, list) else []
    except (OSError, json.JSONDecodeError):
        print(f"No se pudo leer {ruta.name}; el archivo se conserva sin modificar.")
        return []


def guardar_lista(ruta: Path, datos: list) -> None:
    CARPETA_DATOS.mkdir(exist_ok=True)
    temporal = ruta.with_suffix(".tmp")
    temporal.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    temporal.replace(ruta)


def buscar_ejemplos_parecidos(mensaje: str, limite: int = 3) -> list:
    """Sugiere categorías de ejemplos revisados; nunca clasifica por sí solo."""
    palabras_vacias = {"para", "como", "hola", "buenas", "gracias", "asep", "quiero", "puedo", "por", "una", "que", "los", "las", "del", "con", "sobre"}
    palabras_nuevas = set(normalizar(mensaje).split()) - palabras_vacias
    if not palabras_nuevas:
        return []

    candidatos = []
    for ejemplo in leer_lista(ARCHIVO_APRENDIZAJE):
        palabras_ejemplo = set(normalizar(ejemplo.get("mensaje", "")).split()) - palabras_vacias
        if not palabras_ejemplo:
            continue
        similitud = len(palabras_nuevas & palabras_ejemplo) / len(palabras_nuevas | palabras_ejemplo)
        candidatos.append((similitud, ejemplo))
    candidatos.sort(key=lambda item: item[0], reverse=True)
    return [(similitud, ejemplo) for similitud, ejemplo in candidatos[:limite] if similitud >= 0.12]


def elegir_categoria() -> str | None:
    categorias = [categoria for categoria in NOMBRES if categoria != "desconocido" and not categoria.startswith("caso_")]
    print("\nElige la categoría correcta:")
    for indice, categoria in enumerate(categorias, start=1):
        print(f"{indice}. {NOMBRES[categoria]}")
    opcion = input("Número de categoría (0 para cancelar): ").strip()
    if not opcion.isdigit() or opcion == "0":
        return None
    indice = int(opcion) - 1
    return categorias[indice] if 0 <= indice < len(categorias) else None


def mostrar_borrador_categoria(categoria: str) -> None:
    respuesta = RESPUESTAS.get(categoria)
    if respuesta:
        print(f"\nBorrador disponible ({respuesta['estado']}):")
        print(respuesta["texto"])
        print("Este borrador no se envía desde el programa.")
    else:
        print("Esta categoría no tiene una respuesta aprobada; requiere atención humana.")


def guardar_ejemplo_validado(mensaje: str, categoria: str) -> None:
    texto_seguro = anonimizar_para_guardar(mensaje)
    ejemplos = leer_lista(ARCHIVO_APRENDIZAJE)
    if any(e.get("mensaje") == texto_seguro and e.get("categoria") == categoria for e in ejemplos):
        print("Ese ejemplo ya está guardado como revisado.")
        return
    ejemplos.append({
        "mensaje": texto_seguro,
        "categoria": categoria,
        "revisado_en": datetime.now().astimezone().isoformat(timespec="seconds"),
    })
    guardar_lista(ARCHIVO_APRENDIZAJE, ejemplos)
    print("Ejemplo anonimizado guardado. Se usará para sugerir casos parecidos; no cambia reglas automáticamente.")


def guardar_en_espera(mensaje: str, motivo: str) -> None:
    pendientes = leer_lista(ARCHIVO_ESPERA)
    pendientes.append({
        "mensaje": anonimizar_para_guardar(mensaje),
        "motivo": motivo,
        "estado": "pendiente",
        "recibido_en": datetime.now().astimezone().isoformat(timespec="seconds"),
    })
    guardar_lista(ARCHIVO_ESPERA, pendientes)
    print("Mensaje anonimizado agregado a la sala de espera local.")


def registrar_revision(mensaje: str, resultado: dict) -> None:
    categoria = resultado["categoria"]
    similares = buscar_ejemplos_parecidos(mensaje)
    if similares:
        print("Casos revisados que podrían parecerse (solo sugerencias):")
        for similitud, ejemplo in similares:
            print(f"- {NOMBRES.get(ejemplo['categoria'], ejemplo['categoria'])} ({similitud:.0%} de palabras compartidas)")

    if categoria == "desconocido":
        print("\n¿Qué hacemos con este mensaje?")
        print("1. Corregir la categoría y guardar como ejemplo revisado")
        print("2. Dejarlo en sala de espera para una persona")
        print("0. No guardar")
        opcion = input("Elige una opción: ").strip()
        if opcion == "1":
            nueva_categoria = elegir_categoria()
            if nueva_categoria:
                guardar_ejemplo_validado(mensaje, nueva_categoria)
                mostrar_borrador_categoria(nueva_categoria)
            else:
                print("No se guardó ningún cambio.")
        elif opcion == "2":
            guardar_en_espera(mensaje, resultado["motivo"])
        return

    print("\n¿La categoría detectada es correcta?")
    print("1. Sí; guardar ejemplo revisado")
    print("2. Corregir categoría y guardar")
    print("3. Dejar en sala de espera")
    print("0. No guardar")
    opcion = input("Elige una opción: ").strip()
    if opcion == "1":
        guardar_ejemplo_validado(mensaje, categoria)
    elif opcion == "2":
        nueva_categoria = elegir_categoria()
        if nueva_categoria:
            guardar_ejemplo_validado(mensaje, nueva_categoria)
            mostrar_borrador_categoria(nueva_categoria)
    elif opcion == "3":
        guardar_en_espera(mensaje, "Revisión humana solicitada por el operador.")


def revisar_sala_espera() -> None:
    pendientes = leer_lista(ARCHIVO_ESPERA)
    indices = [i for i, item in enumerate(pendientes) if item.get("estado") == "pendiente"]
    if not indices:
        print("La sala de espera está vacía.")
        return
    print("\nMensajes pendientes (texto anonimizado):")
    for numero, indice in enumerate(indices, start=1):
        print(f"{numero}. {pendientes[indice]['mensaje'][:180]}")
    opcion = input("Número para revisar (0 para volver): ").strip()
    if not opcion.isdigit() or opcion == "0":
        return
    posicion = int(opcion) - 1
    if not 0 <= posicion < len(indices):
        print("Número no válido.")
        return
    indice = indices[posicion]
    categoria = elegir_categoria()
    if not categoria:
        return
    item = pendientes[indice]
    item["estado"] = "revisado"
    item["categoria"] = categoria
    item["revisado_en"] = datetime.now().astimezone().isoformat(timespec="seconds")
    guardar_lista(ARCHIVO_ESPERA, pendientes)
    guardar_ejemplo_validado(item["mensaje"], categoria)
    mostrar_borrador_categoria(categoria)


def mostrar_opciones() -> None:
    print("\nCategorías reconocidas:")
    for categoria in (c for c in NOMBRES if not c.startswith("caso_")):
        respuesta = RESPUESTAS.get(categoria)
        if respuesta:
            detalle = "borrador disponible; pendiente de aprobación"
        elif categoria == "desconocido":
            detalle = "revisión humana"
        else:
            detalle = "revisión humana; falta respuesta/enlace aprobado"
        print(f"- {NOMBRES[categoria]}: {detalle}")
    print(f"- Workflow definitivo: {len(CASOS_WORKFLOW)} activadores cargados desde {ARCHIVO_WORKFLOW.name}")
    faltantes = WORKFLOW_DATA.get("numeros_faltantes", [])
    if faltantes:
        print("- Números ausentes en el DOCX:", ", ".join(f"{n:03d}" for n in faltantes))


def main() -> None:
    print("=== Asistente local de ASEP ===")
    print("1. Analizar un mensaje y preparar una respuesta")
    print("2. Ver categorías y disponibilidad")
    print("3. Revisar sala de espera")
    print("0. Salir")
    while True:
        opcion = input("\nElige una opción: ").strip()
        if opcion == "0":
            print("Hasta luego.")
            break
        if opcion == "1":
            mensaje = input("Pega aquí el mensaje recibido: ").strip()
            if mensaje:
                resultado = mostrar_resultado(mensaje)
                registrar_revision(mensaje, resultado)
            else:
                print("No ingresaste un mensaje.")
        elif opcion == "2":
            mostrar_opciones()
        elif opcion == "3":
            revisar_sala_espera()
        else:
            print("Opción no válida. Escribe 1, 2, 3 o 0.")


if __name__ == "__main__":
    main()
