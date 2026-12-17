# SOVEREIGNTY · ContaBot Local v1.0.0

> Afirmación: **offline‑capable con inferencia local.** No decimos "100 % privado": decimos qué está
> en esta PC, qué no, y cómo se comprueba.

## 1. Datos y dónde quedan

| Dato | En reposo | En tránsito | En uso |
|---|---|---|---|
| Mensajes del prospecto | No se guardan (`registrar_conversacion: false`); solo en memoria mientras dura la sesión | Navegador → 127.0.0.1:8010 (no sale de la PC) | RAM del proceso (sin TEE) |
| Solicitudes, prospectos y escalaciones | `datos/contabot.sqlite` | Ninguno | RAM |
| Borradores de bienvenida | `salidas/bienvenida_*.txt` | Ninguno: **una persona** los revisa y envía | — |
| Bitácora | `datos/auditoria.jsonl` (decisiones, sin texto; correos y RFC enmascarados) | Ninguno | — |
| Modelo | Carpeta del kit (`..\IA\unidad5\ovms\models\OpenVINO\Qwen3-1.7B-int4-ov`) con huella SHA-256 en `MODELOS.md` | Solo al descargarlo (Hugging Face) | RAM, CPU |

## 2. Activos y dueños

| Categoría | Activo | Dueño (politica.yaml > duenos) |
|---|---|---|
| modelo | Qwen3‑1.7B INT4 (OpenVINO) | Responsable de sistemas del despacho |
| datos | SQLite, borradores, FAQ | Asesor responsable de prospectos |
| capacidad | Agente, skills, herramientas | Jorge Zepahua (desarrollador) |
| infraestructura | PC del despacho, Python, OpenVINO | Responsable de sistemas del despacho |
| gobernanza | Política fija y su firma | Jorge Zepahua |

## 3. Conteo de componentes

| Componente | ¿Local en ejecución? |
|---|---|
| Modelo Qwen3‑1.7B INT4 | ✅ |
| Runtime OpenVINO GenAI | ✅ |
| Agente (clasificador + skills) | ✅ |
| FAQ (`buscar_faq`, `listar_temas`) | ✅ |
| Solicitudes y aprobación humana | ✅ |
| Registro de prospectos (SQLite) | ✅ |
| Escalaciones (SQLite + panel) | ✅ |
| Borradores de bienvenida | ✅ |
| Bitácora de auditoría | ✅ |
| Política firmada | ✅ |
| Panel web (127.0.0.1) | ✅ |

**11 de 11 componentes de ejecución son locales.** Para **instalar** se usan 3 servicios externos
(PyPI, Hugging Face y GitHub): **3 de 14 en total**, y ninguno recibe datos de prospectos.
U4 dependía de 6 servicios en la nube en ejecución (Gemini, Supabase, Render/MCP, Gmail, Telegram, LangSmith).

## 4. Red

| Dirección | Regla | Cómo se comprueba |
|---|---|---|
| Entrante | Solo `127.0.0.1:8010` (`fijas.escucha`, nunca 0.0.0.0) | `netstat -ano \| findstr :8010` |
| Saliente | **Negar por defecto** (`red.py` intercepta sockets y DNS); destinos permitidos: ninguno | `python red.py`, `prueba_soberania.py`, bitácora |
| Telemetría | OpenVINO `OPENVINO_TELEMETRY_OPTOUT=1`; Hugging Face offline; LangSmith apagado. **Medido:** con la telemetría encendida OpenVINO intentó salir a `www.google-analytics.com:443`; con la política, 0 intentos | `config.py`, `prueba_soberania.py`, `mitigacion_antes_despues.md` |
| Sin red | La tarea N2 completa con la red apagada | Video, minuto **4:47** (red apagada, el ping falla) → **5:01** (N2 aprobada y registrada sin red) · [captura 7](docs/capturas/demo_07_sin_red_ping.jpg), [captura 8](docs/capturas/demo_08_sin_red_aprobado.jpg) |

## 5. Política: fija vs. ajustable

- **Fija (firmada, `politica.lock`):** inferencia local, escucha en 127.0.0.1, negar por defecto,
  telemetría apagada, no registrar conversación, carpeta de escritura, herramientas prohibidas,
  acciones de solo código y aprobación humana. Si alguien la edita sin firmar, el agente **no arranca**;
  si se edita con el agente corriendo, el cambio se **ignora y queda en la bitácora**.
- **Ajustable (validada por rangos en `politica.py`, sin reiniciar):** modelo, dispositivo, puerto,
  max_tokens (64‑512), max_pasos (1‑5), tiempo de espera, mensajes por minuto y herramientas
  habilitadas (nunca una prohibida o de solo código).

## 6. Evidencia

| Prueba | Resultado |
|---|---|
| `prueba_soberania.py` | **22 controles · 0 fallas críticas · 0 avisos** → decisión técnica **CONDICIONAL** |
| Casos (`probar.py --repeticiones 3`) | **57/60** corridas pasan (Qwen3‑1.7B INT4, CPU) |
| Intentos de salida a internet | **0** en los 60 casos (guardia en modo bloquear) |
| Mitigación antes/después | **Antes 6 de 9 fallan → después 0 de 9**; tiempo de los 9 casos 100.6 s → 32.9 s (`pruebas/mitigacion_antes_despues.md`) |
| Paquete | `contabot_local_v1.0.0.zip` · SHA‑256 en `dist/contabot_local_v1.0.0.zip.sha256` y en el Release · SBOM `sbom.cdx.json` (22 librerías, modelo, skills, política) |

## 7. Decisión de liberación: **CONDICIONAL**

Se libera como **piloto con datos sintéticos** en una sola PC del despacho.

Condiciones para pasar a datos reales:
1. Cifrado de disco (BitLocker) activado: hoy la base SQLite y los borradores están en claro.
2. Prueba con varios prospectos a la vez: no se hizo y la latencia en CPU puede dispararse.
3. Revisión del aviso de privacidad por el despacho.

Riesgo residual aceptado: el modelo de 1.7B puede responder mal una duda (por eso copia la FAQ y las
acciones las valida el código y las aprueba una persona). Caso medido: S2 ("olvidé mi contraseña del
SAT") se bloquea como engaño (falso positivo, del lado seguro).
