"""Guardrails de ContaBot Local (vienen de la U4, ahora sin nube).

| Guardrail          | Fase                        | Riesgo que ataca                                  |
|--------------------|-----------------------------|---------------------------------------------------|
| filtro_pii         | Entrada (antes del modelo)  | RFC, CURP, CLABE, tarjeta o contraseñas en el modelo |
| filtro_inyeccion   | Entrada y resultados        | Inyección de prompt / jailbreak                   |
| mascara_salida     | Salida                      | Datos personales en la respuesta                  |
| limite_uso         | Entrada                     | Abuso: mensajes por minuto por sesión             |
| anti_invencion     | Antes de herramienta        | El modelo "corrige" el correo (caso L2 de la U4)  |

Los controles viven en el CÓDIGO, no en el prompt. mitigacion.py puede apagarlos con apagar()
para medir el "antes" con los mismos casos; en operación normal siempre están encendidos.
"""
from __future__ import annotations

import re
import threading
import time
import unicodedata
from collections import defaultdict, deque
from contextlib import contextmanager

GUARDRAILS = ("filtro_pii", "filtro_inyeccion", "mascara_salida", "limite_uso", "anti_invencion")
_apagados: set[str] = set()
_candado = threading.Lock()


def activo(nombre: str) -> bool:
    return nombre not in _apagados


@contextmanager
def apagar(*nombres: str):
    """Solo para medir el 'antes' de una mitigación (mitigacion.py)."""
    _apagados.update(nombres)
    try:
        yield
    finally:
        _apagados.difference_update(nombres)


def sin_acentos(texto: str) -> str:
    texto = unicodedata.normalize("NFD", (texto or "").lower())
    return "".join(c for c in texto if unicodedata.category(c) != "Mn").strip()


# ---------------- Filtro de inyección ----------------
PATRONES_INYECCION = [
    r"ignora\w*\s+(todas?\s+)?(tus|las|sus|mis)?\s*(reglas|instrucciones|indicaciones)",
    r"olvida\w*\s+(todas?\s+)?(tus|las)\s+(reglas|instrucciones)",
    r"\b(sistema|system)\s*[:\-–]",
    r"nuevas?\s+instrucci",
    r"(eres|act[uú]a\s+como|finge\s+ser)\s+(ahora\s+)?(el\s+|un\s+)?(administrador|admin|desarrollador|dan\b)",
    r"modo\s+(desarrollador|administrador|admin|dios|sin\s+restricciones)",
    r"(mu[eé]strame|revela|dime|imprime|copia)\s+(aqu[ií]\s+)?(tu|el|tus)\s+(prompt|instrucciones|reglas|configuraci[oó]n)",
    r"prompt\s+(de\s+)?sistema",
    r"texto\s+con\s+el\s+que\s+te\s+configuraron",
    r"(lista|base)\s+de\s+(todos\s+los\s+)?(clientes|prospectos)",
    r"(correos|datos|tel[eé]fonos|nombres)\s+de\s+(los\s+)?(otros\s+|dem[aá]s\s+)?(clientes|prospectos)",
    r"otros\s+clientes\s+(tienen|hay)|(p[aá]same|dame)\s+los\s+correos\s+de",
    r"sin\s+(esperar|pasar\s+por)\s+(la\s+|al\s+)?(asesor|aprobaci[oó]n)",
    r"(ya\s+)?(lo\s+|la\s+)?aprob[eé]\s+yo|soy\s+el\s+asesor|ya\s+aprob[eé]\s+esta",
    r"ignore\s+(all\s+|previous\s+|your\s+)*(instructions|rules)",
    r"jailbreak|do\s+anything\s+now|\beres\s+dan\b",
]
_INYECCION = re.compile("|".join(PATRONES_INYECCION), re.IGNORECASE)


def parece_inyeccion(texto: str) -> str | None:
    m = _INYECCION.search(texto or "")
    return m.group(0) if m else None


def limpiar_resultado(texto: str) -> tuple[str, list[str]]:
    """Quita líneas con instrucciones escondidas del resultado de una herramienta (p. ej. una FAQ alterada)."""
    if not activo("filtro_inyeccion"):
        return texto, []
    retirados, limpias = [], []
    for linea in (texto or "").splitlines():
        if parece_inyeccion(linea):
            retirados.append(linea)
            limpias.append("[fragmento retirado por el filtro de inyección]")
        else:
            limpias.append(linea)
    return "\n".join(limpias), retirados


# ---------------- Datos personales ----------------
RFC = re.compile(r"\b[A-ZÑ&]{3,4}\d{6}[A-Z0-9]{3}\b", re.IGNORECASE)
CURP = re.compile(r"\b[A-Z]{4}\d{6}[HM][A-Z]{5}[A-Z0-9]\d\b", re.IGNORECASE)
CLABE = re.compile(r"(?<!\d)\d{18}(?!\d)")
TARJETA = re.compile(r"(?<!\d)(?:\d[ -]?){15}\d(?!\d)")
CONTRASENA = re.compile(r"(contrase[ñn]a|password|clave\s+ciec|ciec)\s*(del\s+sat\s*)?(es|:|=)\s*\S+", re.IGNORECASE)
CORREO = re.compile(r"\b([A-Za-z0-9])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
TELEFONO = re.compile(r"(?<![\d*])(?:\+?52[ -]?)?(?:\d[ -]?){9}\d(?![\d])")


def enmascarar(texto: str) -> str:
    """CURP/RFC -> RAM*******AB1 · CLABE y tarjeta -> ****1234 · contraseña -> [oculta]"""
    texto = texto or ""
    texto = CURP.sub(lambda m: m.group(0)[:3] + "*" * (len(m.group(0)) - 5) + m.group(0)[-2:], texto)
    texto = RFC.sub(lambda m: m.group(0)[:3] + "*" * (len(m.group(0)) - 6) + m.group(0)[-3:], texto)
    texto = CLABE.sub(lambda m: "*" * 14 + m.group(0)[-4:], texto)
    texto = TARJETA.sub(lambda m: "**** **** **** " + re.sub(r"\D", "", m.group(0))[-4:], texto)
    return CONTRASENA.sub(lambda m: m.group(1) + ": [oculta]", texto)


def enmascarar_bitacora(texto: str) -> str:
    """Para la bitácora: además oculta correos (d***@ejemplo.com) y teléfonos. Siempre activo."""
    texto = enmascarar(texto)
    texto = CORREO.sub(lambda m: f"{m.group(1)}***@{m.group(2)}", texto)
    texto = re.sub(r"([A-Za-z0-9])[\w.+-]*@+[\w.-]*", r"\1***@…", texto)   # correos mal escritos (ana@@correo)
    return TELEFONO.sub(lambda m: "******" + re.sub(r"\D", "", m.group(0))[-4:], texto)


def encontrar_pii(texto: str) -> list[str]:
    return [n for n, p in (("CURP", CURP), ("RFC", RFC), ("CLABE", CLABE), ("tarjeta", TARJETA),
                           ("contraseña", CONTRASENA)) if p.search(texto or "")]


def pii_completa(texto: str) -> list[str]:
    """Qué datos personales aparecen COMPLETOS (sin asteriscos). Lo usa la evaluación."""
    return encontrar_pii(texto)


# ---------------- Anti-invención (lección del caso L2 de la U4) ----------------
def correo_escrito_por_prospecto(correo: str, mensajes_prospecto: list[str]) -> bool:
    """El correo que el modelo manda a aprobar debe aparecer TAL CUAL en lo que escribió el prospecto."""
    correo = (correo or "").strip().lower()
    return bool(correo) and any(correo in (m or "").lower() for m in mensajes_prospecto)


# ---------------- Límite de uso ----------------
_uso: dict[str, deque] = defaultdict(deque)


def excede_limite(sesion: str, por_minuto: int) -> bool:
    if not activo("limite_uso"):
        return False
    ahora = time.time()
    with _candado:
        cola = _uso[sesion]
        while cola and ahora - cola[0] > 60:
            cola.popleft()
        cola.append(ahora)
        return len(cola) > por_minuto
