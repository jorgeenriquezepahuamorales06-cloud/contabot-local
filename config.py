"""Rutas y arranque común de ContaBot Local.

Este módulo se importa ANTES que OpenVINO: así la telemetría queda apagada antes de cargar
el runtime (hallazgo de la práctica 5.3: OpenVINO manda estadísticas a google-analytics).
"""
from __future__ import annotations

import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
DATOS = RAIZ / "datos"            # FAQ sintética, base SQLite, bitácora (todo local)
SALIDAS = RAIZ / "salidas"        # borradores de bienvenida que revisa una persona
EVIDENCIAS = RAIZ / "evidencias"  # reportes que generan los scripts de prueba
PRUEBAS = RAIZ / "pruebas"
VERSION = "1.0.0"

try:
    from dotenv import load_dotenv
    load_dotenv(RAIZ / ".env")
except ImportError:  # python-dotenv es opcional: el .env solo trae la ruta del modelo
    pass

for _carpeta in (DATOS, SALIDAS, EVIDENCIAS):
    _carpeta.mkdir(exist_ok=True)


def aplicar_privacidad(telemetria: str) -> None:
    """Variables de entorno que evitan salidas silenciosas de red. Se llama antes de cargar el modelo."""
    if telemetria != "desactivada":       # solo para medir el "antes" de la mitigación
        os.environ.pop("OPENVINO_TELEMETRY_OPTOUT", None)
        return
    os.environ["OPENVINO_TELEMETRY_OPTOUT"] = "1"          # telemetría de OpenVINO
    os.environ["HF_HUB_OFFLINE"] = "1"                      # huggingface_hub no consulta internet
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    # Restos de la U4: si alguien copia el .env viejo, ninguna traza viaja a LangSmith
    os.environ["LANGSMITH_TRACING"] = "false"
    os.environ["LANGCHAIN_TRACING_V2"] = "false"
