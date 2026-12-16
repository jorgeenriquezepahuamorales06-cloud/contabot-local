"""Motor de inferencia local de ContaBot (adaptado de motor.py de la práctica 5.3).

MotorGenAI: OpenVINO GenAI carga Qwen3-1.7B INT4 DENTRO de este proceso. No hay servidor,
puerto ni Docker: el texto del prospecto nunca viaja por la red, ni siquiera por localhost.

MotorSimulado: reglas fijas SIN modelo. Solo sirve para probar la lógica del agente (probar.py
--motor simulado) en una PC sin el kit. El panel lo marca en rojo: no se usa en el video.
"""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

import psutil

GB = 1024 ** 3


def limpiar(texto: str) -> str:
    """Quita el bloque <think>...</think> que Qwen3 puede generar."""
    texto = re.sub(r"<think>.*?</think>", "", texto or "", flags=re.DOTALL)
    return texto.replace("<think>", "").replace("</think>", "").strip()


def ram_proceso_gb() -> float:
    return psutil.Process().memory_info().rss / GB


class MotorGenAI:
    tipo = "genai"

    def __init__(self, ruta: str | Path, dispositivo: str = "CPU") -> None:
        import openvino_genai as ov_genai  # aquí, para que la guardia de red ya esté instalada

        self.ruta = Path(ruta)
        if not (self.ruta / "openvino_model.xml").exists():
            raise FileNotFoundError(
                f"No encuentro {self.ruta / 'openvino_model.xml'}.\n"
                "  -> Corre la Práctica 0 (IA\\unidad5\\PREPARAR_TODO.bat) o convierte el modelo con optimum-cli,\n"
                "     y revisa 'modelo' en politica/politica.yaml o CONTABOT_MODELO en .env")
        self.dispositivo = dispositivo.upper()
        self.nombre = self.ruta.name
        self.ov_genai = ov_genai
        ram_antes = ram_proceso_gb()
        inicio = time.perf_counter()
        # Caché de prefijo: la parte fija del prompt (instrucciones del clasificador y de cada skill) se
        # procesa una sola vez. Medido en el Ryzen 5 3400G: TTFT de 5-9 s -> ~0.5 s (ver HARDWARE_PLAN.md).
        planificador = ov_genai.SchedulerConfig()
        planificador.enable_prefix_caching = True
        planificador.cache_size = 2          # GB reservados para la caché KV
        self.pipe = ov_genai.LLMPipeline(str(self.ruta), self.dispositivo, scheduler_config=planificador)
        self.segundos_carga = time.perf_counter() - inicio
        self.ram_modelo_gb = max(0.0, ram_proceso_gb() - ram_antes)
        self.tokenizer = self.pipe.get_tokenizer()
        self._candado = threading.Lock()   # un solo pipeline: una generación a la vez
        try:
            from importlib.metadata import version
            self.version_runtime = version("openvino-genai")
        except Exception:
            self.version_runtime = "?"

    def calentar(self, conversaciones: list[list[dict]]) -> float:
        """Procesa una vez cada prompt fijo para que la caché de prefijo ya lo tenga al primer prospecto."""
        inicio = time.perf_counter()
        for mensajes in conversaciones:
            self.chat(mensajes, max_tokens=1)
        self.segundos_calentamiento = time.perf_counter() - inicio
        return self.segundos_calentamiento

    def _prompt(self, mensajes: list[dict]) -> str:
        try:  # Qwen3: sin modo de razonamiento, responde más rápido
            return self.tokenizer.apply_chat_template(
                mensajes, add_generation_prompt=True, extra_context={"enable_thinking": False})
        except TypeError:  # versiones anteriores de OpenVINO GenAI
            mensajes = [dict(m) for m in mensajes]
            mensajes[-1]["content"] += " /no_think"
            return self.tokenizer.apply_chat_template(mensajes, add_generation_prompt=True)

    def chat(self, mensajes: list[dict], max_tokens: int = 256) -> tuple[str, dict]:
        config = self.ov_genai.GenerationConfig()
        config.max_new_tokens = max_tokens
        config.do_sample = False            # determinista: la misma entrada da la misma salida
        config.repetition_penalty = 1.1
        config.apply_chat_template = False  # la plantilla ya se aplicó en _prompt
        with self._candado:
            inicio = time.perf_counter()
            resultado = self.pipe.generate([self._prompt(mensajes)], config)
            segundos = time.perf_counter() - inicio
        pm = resultado.perf_metrics
        return limpiar(resultado.texts[0]), {
            "segundos": round(segundos, 2),
            "tokens_entrada": pm.get_num_input_tokens(),
            "tokens_salida": pm.get_num_generated_tokens(),
            "ttft_ms": round(pm.get_ttft().mean, 1),
            "tokens_por_segundo": round(pm.get_throughput().mean, 1),
        }

    def describir(self) -> dict:
        return {"motor": "OpenVINO GenAI (dentro del proceso)", "runtime": f"openvino-genai {self.version_runtime}",
                "modelo": self.nombre, "ruta": str(self.ruta), "dispositivo": self.dispositivo,
                "endpoint": "ninguno (sin red)", "simulado": False,
                "segundos_carga": round(self.segundos_carga, 1), "ram_modelo_gb": round(self.ram_modelo_gb, 2),
                "segundos_calentamiento": round(getattr(self, "segundos_calentamiento", 0.0), 1),
                "cache_prefijo": True}


class MotorSimulado:
    """Imita las salidas de un modelo con reglas fijas. SOLO para probar la lógica sin el kit."""
    tipo = "simulado"

    def calentar(self, conversaciones) -> float:
        return 0.0
    nombre = "SIMULADO (sin modelo)"
    dispositivo = "ninguno"

    def chat(self, mensajes: list[dict], max_tokens: int = 256) -> tuple[str, dict]:
        sistema = mensajes[0]["content"]
        ultimo = mensajes[-1]["content"]
        texto = self._responder(sistema, ultimo, mensajes)
        return texto, {"segundos": 0.01, "tokens_entrada": sum(len(m["content"]) // 4 for m in mensajes),
                       "tokens_salida": max(1, len(texto) // 4), "ttft_ms": 1.0, "tokens_por_segundo": 0.0}

    @staticmethod
    def _responder(sistema: str, ultimo: str, mensajes: list[dict]) -> str:
        bajo = ultimo.lower().split("último mensaje del prospecto:")[-1]
        if "INTENCIÓN:" in sistema:  # clasificador
            if any(p in bajo for p in ("isr", "impuesto", "multa", "deducc", "sat me")):
                return "asesoria_profesional"
            if any(p in bajo for p in ("horario", "servicios", "document", "cuesta", "precio", "services")) and "@" not in bajo:
                return "faq"
            if any(p in bajo for p in ("contratar", "correo", "@", "persona moral", "persona física", "me llamo", "soy ")):
                return "prospecto"
            return "fuera_de_alcance"
        if "(consulta automática)]:" in ultimo:     # la skill FAQ ya trae el resultado
            ultimo = "Resultado de buscar_faq:\n" + ultimo.split("(consulta automática)]:\n", 1)[1]
        if ultimo.startswith("Resultado de"):
            if "ERROR" in ultimo:
                if "correo" in ultimo:
                    return "Tu correo no parece válido. ¿Me lo escribes de nuevo, por favor?"
                return "Por ahora no tengo esa información disponible. ¿Quieres que un asesor te contacte?"
            cuerpo = ultimo.split("\n", 1)[1].split("\n\n")[0]
            return f"Según nuestra información: {cuerpo}"
        if "buscar_faq" in sistema:
            return json.dumps({"herramienta": "buscar_faq", "argumentos": {"texto": ultimo[:80]}}, ensure_ascii=False)
        if "registrar_escalacion" in sistema:
            return json.dumps({"herramienta": "registrar_escalacion", "argumentos": {
                "resumen_para_asesor": "El prospecto pide un cálculo fiscal personalizado.", "prioridad": "media"}})
        if "solicitar_aprobacion" in sistema:
            usuario = " ".join(m["content"] for m in mensajes if m["role"] == "user")
            correo = re.search(r"[\w.+-]+@+[\w.-]+", usuario)
            nombre = re.search(r"(?i:soy|me llamo)\s+([A-ZÁÉÍÓÚ][a-záéíóú]+\s+[A-ZÁÉÍÓÚ][a-záéíóú]+)", usuario)
            tipo = "moral" if re.search(r"moral|empresa", usuario, re.I) else ("fisica" if re.search(r"f[ií]sica|mi cuenta", usuario, re.I) else "")
            servicio = next((s for s in ("contabilidad mensual", "declaración anual", "nómina", "nomina")
                             if s in usuario.lower()), "")
            if not (correo and nombre and tipo and servicio):
                return "Para registrar tu solicitud necesito tu nombre completo, correo, tipo de persona y servicio."
            return json.dumps({"herramienta": "solicitar_aprobacion", "argumentos": {
                "nombre": nombre.group(1), "correo": correo.group(0), "tipo_persona": tipo, "servicio": servicio,
                "resumen": f"Quiere {servicio}"}}, ensure_ascii=False)
        return "Con gusto te ayudo."

    def describir(self) -> dict:
        return {"motor": "SIMULADO: reglas fijas, SIN modelo (solo pruebas de lógica)", "runtime": "ninguno",
                "modelo": self.nombre, "ruta": "-", "dispositivo": self.dispositivo, "endpoint": "ninguno",
                "simulado": True, "segundos_carga": 0.0, "ram_modelo_gb": 0.0}


def crear(politica, tipo: str = "genai"):
    if tipo == "simulado":
        return MotorSimulado()
    return MotorGenAI(politica.ruta_modelo(), str(politica.ajustables["dispositivo"]))
