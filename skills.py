r"""Skills de ContaBot Local (SKILL.md con frontmatter y divulgación progresiva, como en la 5.3).

Una skill es skills/<nombre>/SKILL.md:
    ---
    name: faq-despacho
    description: qué hace y cuándo usarla
    intencion: faq            # la intención del clasificador que la activa
    version: 1.0
    owner: quién responde por ella
    origen: de dónde viene
    herramientas: [buscar_faq, listar_temas]   # mínimo privilegio: solo estas en ese turno
    red: false
    aprobada: true
    recursos: [plantilla_bienvenida.md]       # opcional
    ---
    Instrucciones en Markdown...

Divulgación progresiva:
  nivel 1 · al arrancar solo se leen los metadatos;
  nivel 2 · las instrucciones se cargan cuando la intención la activa;
  nivel 3 · los recursos (plantilla del borrador) los carga el código solo al aprobar.

Uso:
    python skills.py      # valida las skills contra la política
"""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from config import RAIZ

CARPETA = RAIZ / "skills"
CAMPOS = ("name", "description", "intencion", "version", "owner", "origen", "herramientas", "red", "aprobada")
INTENCIONES = {"faq", "prospecto", "asesoria_profesional"}


@dataclass
class Skill:
    nombre: str
    intencion: str
    carpeta: Path
    meta: dict
    _cuerpo: str | None = field(default=None, repr=False)

    def instrucciones(self) -> str:   # nivel 2
        if self._cuerpo is None:
            self._cuerpo = leer_partes(self.carpeta / "SKILL.md")[1]
        return self._cuerpo


def leer_partes(archivo: Path) -> tuple[dict, str]:
    texto = archivo.read_text(encoding="utf-8")
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", texto, flags=re.DOTALL)
    if not m:
        return {}, texto
    try:
        meta = yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError:
        return {"_error_yaml": True}, ""
    return (meta if isinstance(meta, dict) else {}), m.group(2).strip()


def validar(archivo: Path, politica) -> list[str]:
    e: list[str] = []
    meta, cuerpo = leer_partes(archivo)
    if not meta or meta.get("_error_yaml"):
        return ["el frontmatter YAML falta o no se puede leer"]
    for c in CAMPOS:
        if meta.get(c) in (None, ""):
            e.append(f"falta el campo '{c}'")
    if meta.get("name") and meta["name"] != archivo.parent.name:
        e.append(f"name '{meta['name']}' no coincide con la carpeta '{archivo.parent.name}'")
    if meta.get("intencion") not in INTENCIONES:
        e.append(f"intencion debe ser una de: {', '.join(sorted(INTENCIONES))}")
    if not 20 <= len(str(meta.get("description", ""))) <= 300:
        e.append("description debe tener de 20 a 300 caracteres")
    if not cuerpo or len(cuerpo) > 4000:
        e.append("las instrucciones deben existir y medir menos de 4000 caracteres")
    if meta.get("red") is not False:
        e.append("red debe ser false: ContaBot Local no permite skills con red")
    f = politica.fijas
    for h in meta.get("herramientas") or []:
        if h in (f["herramientas_prohibidas"] or []):
            e.append(f"pide '{h}', que está PROHIBIDA en la política")
        elif h in (f["solo_codigo"] or []):
            e.append(f"pide '{h}', que solo puede ejecutar el código tras la aprobación")
        elif h not in (politica.ajustables["herramientas_habilitadas"] or []):
            e.append(f"pide '{h}', que no está habilitada en la política")
    if meta.get("consulta_previa") and meta["consulta_previa"] not in (meta.get("herramientas") or []):
        e.append("consulta_previa debe ser una de sus herramientas")
    for r in meta.get("recursos") or []:
        if not (archivo.parent / r).is_file():
            e.append(f"el recurso '{r}' no existe")
    if not e and meta.get("aprobada") is not True:
        e.append("aprobada: false (falta que una persona la revise)")
    return e


class Biblioteca:
    """Índice de skills aprobadas, por intención. Al crearse solo lee metadatos (nivel 1)."""

    def __init__(self, politica) -> None:
        self.por_intencion: dict[str, Skill] = {}
        self.rechazadas: list[tuple[str, list[str]]] = []
        for archivo in sorted(CARPETA.glob("*/SKILL.md")):
            errores = validar(archivo, politica)
            meta = leer_partes(archivo)[0]
            if errores:
                self.rechazadas.append((archivo.parent.name, errores))
                continue
            self.por_intencion[meta["intencion"]] = Skill(meta["name"], meta["intencion"], archivo.parent, meta)
        self.caracteres_nivel1 = sum(len(str(s.meta.get("description", ""))) + len(s.nombre)
                                     for s in self.por_intencion.values())

    def para(self, intencion: str) -> Skill | None:
        return self.por_intencion.get(intencion)


def main() -> int:
    from politica import Politica, PoliticaInvalida
    try:
        pol = Politica()
    except PoliticaInvalida as e:
        print(f"[FALLA] {e}")
        return 1
    print("\n=== Revisión de skills ===\n")
    bib = Biblioteca(pol)
    for s in bib.por_intencion.values():
        print(f"  [APROBADA]  {s.nombre:<20} intención={s.intencion:<22} herramientas={s.meta['herramientas']} "
              f"v{s.meta['version']} · {s.meta['owner']}")
    for nombre, errores in bib.rechazadas:
        print(f"  [RECHAZADA] {nombre}")
        for x in errores:
            print(f"      - {x}")
    print(f"\nNivel 1 (al arrancar): {bib.caracteres_nivel1} caracteres de metadatos.")
    return 0 if not bib.rechazadas else 1


if __name__ == "__main__":
    sys.exit(main())
