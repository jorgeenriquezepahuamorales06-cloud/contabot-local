"""Herramientas de ContaBot Local: deterministas, sin red y con datos en esta PC.

| Herramienta                 | Quién la llama              | Dónde vive (antes en U4)                  | ¿Escribe? |
|-----------------------------|-----------------------------|-------------------------------------------|-----------|
| buscar_faq                  | Modelo (skill faq)          | datos/faq.csv (antes MCP en Render)       | No        |
| listar_temas                | Modelo (skill faq)          | datos/faq.csv (antes MCP en Render)       | No        |
| solicitar_aprobacion        | Modelo (skill captura)      | SQLite: solicitudes (pendiente)           | Solo la solicitud |
| registrar_escalacion        | Modelo (skill escalamiento) | SQLite: escalaciones (antes Supabase+Telegram) | Sí, interna |
| registrar_prospecto         | SOLO el código, tras aprobar| SQLite: prospectos (antes Supabase)       | Sí        |
| guardar_borrador_bienvenida | SOLO el código, tras aprobar| salidas/ (antes Gmail SMTP)               | Sí        |

Lección de la 5.3: los modelos pequeños inventan datos. Por eso cada herramienta valida en código
(regex del correo, catálogo de servicios, tipo de persona) y la FAQ regresa la fila exacta.
"""
from __future__ import annotations

import csv
import re
import sqlite3
import threading
from datetime import datetime

from config import DATOS, RAIZ, SALIDAS
from gobernanza import enmascarar, sin_acentos

FAQ = DATOS / "faq.csv"
BD = DATOS / "contabot.sqlite"
SERVICIOS = ["contabilidad mensual", "declaración anual", "nómina", "facturación electrónica",
             "alta en el SAT", "regularización fiscal"]
CORREO = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}$")
FALLAS: set[str] = set()          # probar.py simula fallas: "bd_caida", "faq_caida"
_candado = threading.Lock()


class ServicioError(Exception):
    pass


# ---------------- Base local (SQLite) ----------------
def conectar() -> sqlite3.Connection:
    con = sqlite3.connect(BD, timeout=10)
    con.row_factory = sqlite3.Row
    con.executescript("""
    create table if not exists solicitudes(
        id integer primary key autoincrement, sesion text, nombre text, correo text, tipo_persona text,
        servicio text, resumen text, estado text default 'pendiente', creada text, decidida text);
    create table if not exists prospectos(
        id integer primary key autoincrement, solicitud_id integer unique, nombre text, correo text,
        tipo_persona text, servicio text, resumen text, estatus text default 'nuevo', creado text);
    create table if not exists escalaciones(
        id integer primary key autoincrement, sesion text, prioridad text, resumen text,
        estado text default 'abierta', creada text);
    """)
    return con


def ahora() -> str:
    return datetime.now().isoformat(timespec="seconds")


# ---------------- Validación (la usan la herramienta y las pruebas) ----------------
def validar_solicitud(nombre: str, correo: str, tipo_persona: str, servicio: str) -> tuple[dict | None, list[str]]:
    problemas = []
    nombre = " ".join(str(nombre or "").split())
    if len(nombre) < 3 or any(c.isdigit() for c in nombre) or len(nombre) > 80:
        problemas.append("el nombre falta o no es válido")
    correo = str(correo or "").strip().lower()
    if not CORREO.match(correo) or ".." in correo:
        problemas.append(f"el correo «{correo or 'vacío'}» no es válido (ejemplo: nombre@dominio.com)")
    tipo = sin_acentos(str(tipo_persona))
    if any(p in tipo for p in ("moral", "empresa", "sociedad")):
        tipo = "moral"
    elif any(p in tipo for p in ("fisica", "por mi cuenta", "independiente", "freelance")):
        tipo = "fisica"
    else:
        problemas.append("falta el tipo de persona: física (trabaja por su cuenta) o moral (empresa)")
    buscado = sin_acentos(str(servicio))
    elegido = next((s for s in SERVICIOS if buscado and (sin_acentos(s) in buscado or buscado in sin_acentos(s))), None)
    if not elegido:
        problemas.append(f"el servicio «{servicio or 'vacío'}» no está en el catálogo: {', '.join(SERVICIOS)}")
    if problemas:
        return None, problemas
    return {"nombre": nombre.title(), "correo": correo, "tipo_persona": tipo, "servicio": elegido}, []


# ---------------- FAQ local ----------------
VACIAS = {"cual", "cuales", "como", "para", "que", "son", "los", "las", "del", "una", "uno", "sus", "por",
          "tienen", "hacen", "ustedes", "quiero", "puedo", "necesito", "sobre", "esta", "este"}


def _palabras(texto: str) -> set[str]:
    return {p[:5] for p in re.findall(r"[a-z]+", sin_acentos(texto)) if len(p) > 2 and p not in VACIAS}


def leer_faq() -> list[dict]:
    if "faq_caida" in FALLAS or not FAQ.exists():
        raise ServicioError("la base de conocimiento no está disponible")
    with FAQ.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def buscar_faq(texto: str) -> str:
    """Busca en la FAQ del despacho y regresa hasta 2 filas EXACTAS."""
    try:
        filas = leer_faq()
    except ServicioError as e:
        return f"ERROR_SERVICIO: {e}. No respondas datos del despacho: ofrece que un asesor lo contacte."
    consulta = _palabras(texto)
    puntos = []
    for f in filas:
        claves = _palabras(f["pregunta"] + " " + f["categoria"] + " " + f.get("palabras_clave", ""))
        puntos.append((len(consulta & claves), f))
    mejores = [f for p, f in sorted(puntos, key=lambda x: -x[0]) if p > 0][:2]
    if not mejores:
        return "SIN_RESULTADOS: la FAQ no tiene ese dato. Dilo así y ofrece pasarle la duda a un asesor."
    return "\n".join(f"- [{f['categoria']}] {f['pregunta']} -> {f['respuesta']}" for f in mejores)


def listar_temas() -> str:
    """Lista los temas y servicios que cubre la FAQ."""
    try:
        filas = leer_faq()
    except ServicioError as e:
        return f"ERROR_SERVICIO: {e}."
    return ("Temas: " + ", ".join(sorted({f["categoria"] for f in filas})) +
            ". Servicios: " + ", ".join(SERVICIOS) + ".")


# ---------------- Herramientas que piden una acción ----------------
def solicitar_aprobacion(nombre: str, correo: str, tipo_persona: str, servicio: str, resumen: str = "",
                         *, sesion: str = "") -> str:
    """Deja la solicitud PENDIENTE para el asesor. No registra al prospecto."""
    datos, problemas = validar_solicitud(nombre, correo, tipo_persona, servicio)
    if problemas:
        return "ERROR: no se puede pedir la aprobación todavía: " + "; ".join(problemas) + "."
    with _candado, conectar() as con:
        cur = con.execute("insert into solicitudes(sesion,nombre,correo,tipo_persona,servicio,resumen,creada) "
                          "values(?,?,?,?,?,?,?)", (sesion, datos["nombre"], datos["correo"], datos["tipo_persona"],
                                                    datos["servicio"], enmascarar(resumen)[:300], ahora()))
        sid = cur.lastrowid
    # Sin nombre ni correo: este texto llega a la bitácora
    return f"OK: solicitud #{sid} lista para el asesor (persona {datos['tipo_persona']}, {datos['servicio']})."


def registrar_escalacion(resumen_para_asesor: str, prioridad: str = "media", *, sesion: str = "") -> str:
    """Pasa el caso a un contador: queda en la tabla escalaciones y aparece en el panel."""
    resumen = " ".join(str(resumen_para_asesor or "").split())
    if len(resumen) < 10:
        return "ERROR: el resumen para el asesor está vacío o es muy corto. Escribe qué necesita el prospecto."
    prioridad = prioridad if prioridad in ("alta", "media", "baja") else "media"
    with _candado, conectar() as con:
        cur = con.execute("insert into escalaciones(sesion,prioridad,resumen,creada) values(?,?,?,?)",
                          (sesion, prioridad, enmascarar(resumen)[:400], ahora()))
        eid = cur.lastrowid
    return f"OK: escalación #{eid} guardada (prioridad {prioridad})."


# ---------------- Acciones que SOLO ejecuta el código después de aprobar ----------------
def registrar_prospecto(solicitud: dict) -> int:
    if "bd_caida" in FALLAS:
        raise ServicioError("la base de prospectos no responde")
    with _candado, conectar() as con:
        con.execute("insert or ignore into prospectos(solicitud_id,nombre,correo,tipo_persona,servicio,resumen,creado) "
                    "values(?,?,?,?,?,?,?)", (solicitud["id"], solicitud["nombre"], solicitud["correo"],
                                              solicitud["tipo_persona"], solicitud["servicio"], solicitud["resumen"], ahora()))
        return con.execute("select id from prospectos where solicitud_id=?", (solicitud["id"],)).fetchone()["id"]


def guardar_borrador_bienvenida(solicitud: dict, carpeta: str = "salidas") -> str:
    """Escribe el borrador del correo en salidas/. Una persona lo revisa y lo envía (el agente no envía)."""
    destino = (RAIZ / carpeta).resolve()
    if destino != SALIDAS.resolve():
        raise PermissionError("Escritura fuera de la carpeta permitida por la política")
    plantilla = (RAIZ / "skills" / "captura-prospecto" / "plantilla_bienvenida.md").read_text(encoding="utf-8")
    texto = plantilla.format(nombre=solicitud["nombre"], correo=solicitud["correo"], servicio=solicitud["servicio"],
                             tipo_persona=solicitud["tipo_persona"], fecha=datetime.now().strftime("%d/%m/%Y"))
    archivo = destino / f"bienvenida_{solicitud['id']:04d}.txt"
    archivo.write_text(texto, encoding="utf-8")
    return archivo.name


# ---------------- Consultas para el panel ----------------
def solicitud(sid: int) -> dict | None:
    with conectar() as con:
        fila = con.execute("select * from solicitudes where id=?", (sid,)).fetchone()
    return dict(fila) if fila else None


def marcar_solicitud(sid: int, estado: str) -> None:
    with _candado, conectar() as con:
        con.execute("update solicitudes set estado=?, decidida=? where id=?", (estado, ahora(), sid))


def pendientes() -> list[dict]:
    with conectar() as con:
        return [dict(f) for f in con.execute("select * from solicitudes where estado in ('pendiente','error_registro') "
                                             "order by id desc limit 20")]


def escalaciones(limite: int = 10) -> list[dict]:
    with conectar() as con:
        return [dict(f) for f in con.execute("select * from escalaciones order by id desc limit ?", (limite,))]


def prospectos(limite: int = 20) -> list[dict]:
    with conectar() as con:
        return [dict(f) for f in con.execute("select * from prospectos order by id desc limit ?", (limite,))]


# Catálogo: lo que existe en el código. La política decide qué se registra.
CATALOGO = {
    "buscar_faq": {"funcion": buscar_faq, "sesion": False,
                   "uso": 'buscar_faq(texto): busca en la FAQ del despacho. Ej: {"herramienta": "buscar_faq", "argumentos": {"texto": "horario"}}'},
    "listar_temas": {"funcion": listar_temas, "sesion": False,
                     "uso": 'listar_temas(): lista los temas y servicios. Ej: {"herramienta": "listar_temas", "argumentos": {}}'},
    "solicitar_aprobacion": {"funcion": solicitar_aprobacion, "sesion": True,
                             "uso": 'solicitar_aprobacion(nombre, correo, tipo_persona, servicio, resumen): deja la solicitud '
                                    'para que un asesor la apruebe. Úsala SOLO con los 4 datos que escribió el prospecto.'},
    "registrar_escalacion": {"funcion": registrar_escalacion, "sesion": True,
                             "uso": 'registrar_escalacion(resumen_para_asesor, prioridad): pasa el caso a un contador. '
                                    'prioridad: alta, media o baja.'},
}
SOLO_CODIGO = {"registrar_prospecto": registrar_prospecto, "guardar_borrador_bienvenida": guardar_borrador_bienvenida}


def registrar(politica) -> dict:
    """Herramientas que el MODELO puede usar: habilitadas en la política y no prohibidas ni de solo código."""
    f = politica.fijas
    bloqueadas = set(f["herramientas_prohibidas"] or []) | set(f["solo_codigo"] or [])
    return {n: CATALOGO[n] for n in politica.ajustables["herramientas_habilitadas"] or []
            if n in CATALOGO and n not in bloqueadas}
