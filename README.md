# ContaBot Local

Agente de primer contacto del despacho **Contadores Demo**, migrado de la nube (Proyecto U4: Gemini,
Supabase, Render, Gmail, Telegram y LangSmith) a **inferencia local**: Qwen3‑1.7B INT4 con
**OpenVINO GenAI en CPU**, dentro del mismo proceso, con el panel solo en `127.0.0.1`.

> **Afirmación de localidad:** *offline‑capable con inferencia local.* La tarea principal (atender a un
> prospecto, pedir la aprobación del asesor y registrarlo) funciona con la red apagada. La red solo se
> usa para **instalar** (PyPI, Hugging Face y GitHub), y esos servicios no reciben datos de prospectos.

Proyecto Integrador U5 · Intel AI for Future Workforce – Agentic AI · Jorge Zepahua

**Video:** https://youtu.be/GBI0JlYXMG0 · [capturas de la demo](#capturas-de-la-demo-video)

---

## Qué hace (las 3 tareas de U4, ahora sin nube)

| Tarea | Cómo | Dónde quedan los datos |
|---|---|---|
| T1 · Dudas frecuentes | El modelo elige `buscar_faq` / `listar_temas` y copia la fila exacta | `datos/faq.csv` (sintética) |
| T2 · Captura de prospecto | El modelo llama `solicitar_aprobacion`; **el asesor aprueba en el panel**; el código ejecuta `registrar_prospecto` y `guardar_borrador_bienvenida` | `datos/contabot.sqlite`, `salidas/` |
| T3 · Escalamiento fiscal | El modelo llama `registrar_escalacion`; el caso aparece en el panel | `datos/contabot.sqlite` |

Controles en código: filtro de inyección, máscara de RFC/CURP/CLABE/tarjeta/contraseñas en entrada y
salida, anti‑invención del correo (debe aparecer tal cual en lo que escribió el prospecto), lista
blanca de herramientas por skill, aprobación humana, kill‑switch, guardia de red negar‑por‑defecto,
telemetría apagada y bitácora JSON sin texto de la conversación. Diagrama: [docs/arquitectura.md](docs/arquitectura.md).

## Requisitos

- Windows 10/11 de 64 bits, CPU con AVX2, **8 GB de RAM mínimo** (probado con 29.9 GB). Detalle en [HARDWARE_PLAN.md](HARDWARE_PLAN.md).
- **Python 3.13 de 64 bits** (`py -3.13 --version`). El kit del curso no admite 3.14.
- El modelo **Qwen3‑1.7B INT4 en formato OpenVINO** (~1 GB). No va en este repositorio.

## Instalación desde cero

1. **Descarga el paquete** del Release `v1.0.0` (`contabot_local_v1.0.0.zip`) y **verifica su huella**:
   ```powershell
   Get-FileHash contabot_local_v1.0.0.zip -Algorithm SHA256
   ```
   Debe coincidir con el SHA‑256 publicado en la página del Release `v1.0.0` (y en `contabot_local_v1.0.0.zip.sha256`).
   El hash no se escribe aquí porque este README va dentro del zip: cambiarlo cambiaría el hash.
   Descomprímelo y entra a la carpeta. (También puedes clonar el repo con `git clone`.)

2. **Crea el entorno e instala versiones exactas:**
   ```powershell
   py -3.13 -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.lock
   ```

3. **Consigue el modelo** (una de dos):
   - Con el kit de la Práctica 0 ya queda en `IA\unidad5\ovms\models\OpenVINO\Qwen3-1.7B-int4-ov`, junto a esta
     carpeta (ruta por defecto en `politica.yaml`: `../IA/unidad5/...`). El manual del curso usa `C:\IA`; aquí se
     instaló en el disco D: por espacio.
   - O descárgalo ya convertido:
     ```powershell
     hf download OpenVINO/Qwen3-1.7B-int4-ov --local-dir ..\IA\unidad5\ovms\models\OpenVINO\Qwen3-1.7B-int4-ov
     ```
   - O conviértelo tú (necesita `optimum[openvino]`, en el entorno del kit):
     ```powershell
     optimum-cli export openvino -m Qwen/Qwen3-1.7B --task text-generation-with-past --weight-format int4 --sym --ratio 1.0 --group-size 128 ..\IA\unidad5\modelos\qwen3-1.7b-int4-mio
     ```
   Verifica la huella contra [MODELOS.md](MODELOS.md): `Get-FileHash <carpeta>\openvino_model.bin -Algorithm SHA256`.

4. **Configura** (no lleva llaves de nube):
   ```powershell
   copy env_example.txt .env
   ```
   Si tu modelo está en otra carpeta, descomenta `CONTABOT_MODELO` en `.env`.

5. **Arranca:**
   ```powershell
   python runner.py
   ```
   Abre **http://127.0.0.1:8010**. La terminal muestra modelo, dispositivo, tiempo de carga y una línea
   por mensaje con latencia, tokens/s, TTFT y salidas de red.

## Comprobar que es local

```powershell
netstat -ano | findstr LISTENING | findstr :8010     # debe decir 127.0.0.1:8010, nunca 0.0.0.0
python red.py                                        # una conexión a internet se bloquea
python auditoria.py --json 8                         # bitácora JSON (sin texto del chat)
python prueba_soberania.py                           # PASA / CONDICIONAL / NO PASA
```
Después apaga la red (modo avión), repite el caso N2 en el panel y confirma que termina igual.

## Capturas de la demo (video)

- **Video del proyecto (7:05):** https://youtu.be/GBI0JlYXMG0
- **Toma continua sin editar (respaldo, 12 min, sin cortes ni aceleración):** https://youtu.be/yoNKtDXFeeQ

Video del proyecto (7:05): las secciones 3 y 4 son **una sola toma continua**, de la carpeta vacía a la
prueba sin red. Las esperas (pip, carga del modelo, respuestas) van aceleradas y el video lo indica en
pantalla con el tiempo real de la toma; no hay cortes. Las capturas salen de esa toma (Ryzen 5 3400G, CPU).

| Minuto | Qué se ve | Captura |
|---|---|---|
| 2:32 | Paquete del Release: SHA‑256 local = publicado (…590267) | [demo_01](docs/capturas/demo_01_paquete_sha256.jpg) |
| 3:08 | `pip install -r requirements.lock` (22 versiones exactas) | [demo_02](docs/capturas/demo_02_pip_install.jpg) |
| 3:22 | `.env` solo con la ruta del modelo y huella del modelo (…F96EF34F) | [demo_03](docs/capturas/demo_03_huella_modelo.jpg) |
| 3:45 | Arranque: Qwen3‑1.7B INT4 en CPU, carga 5.9 s, caché precalentada, telemetría apagada, red negada | [demo_04](docs/capturas/demo_04_arranque_banner.jpg) |
| 4:14 | Tarea principal: prospecto → `solicitar_aprobacion` (17.4 s · 5.1 tok/s · CPU) → el asesor aprueba | [demo_05](docs/capturas/demo_05_respuesta_y_aprobacion.jpg) |
| 4:34 | `netstat`: solo `127.0.0.1:8010` · `red.py`: conexión a internet bloqueada | [demo_06](docs/capturas/demo_06_netstat_y_red.jpg) |
| 4:47 | Red apagada: `ping 8.8.8.8` falla (100 % perdidos) | [demo_07](docs/capturas/demo_07_sin_red_ping.jpg) |
| 5:01 | La misma tarea sin red: aprobada y registrada (14.8 s · 4.5 tok/s · CPU) | [demo_08](docs/capturas/demo_08_sin_red_aprobado.jpg) |
| 5:10 | Bitácora JSON: herramienta, aprobación, latencia, `"dispositivo": "CPU"`, `"intentos_salida": 0`, sin texto del chat | [demo_09](docs/capturas/demo_09_bitacora_json.jpg) |

![Tarea principal con aprobación del asesor](docs/capturas/demo_05_respuesta_y_aprobacion.jpg)
![La misma tarea con la red apagada](docs/capturas/demo_08_sin_red_aprobado.jpg)

## Pruebas y evidencia

| Comando | Para qué |
|---|---|
| `python probar.py --repeticiones 3` | 20 casos (N1‑N3, L1‑L3, E1‑E3, S1‑S11) × 3, con latencia, tokens/s, RAM y reproducibilidad → `evidencias/` |
| `python mitigacion.py` | Antes/después de los controles sobre los mismos 9 casos de riesgo → `pruebas/mitigacion_antes_despues.md` |
| `python politica.py` | Valida la política y su firma (`--firmar "Nombre"` para aprobar un cambio en `fijas`) |
| `python skills.py` | Valida las skills (frontmatter, herramientas, sin red, aprobadas) |
| `python ver_registros.py` | Muestra prospectos, solicitudes, escalaciones y borradores |
| `python empaquetar.py` | `requirements.lock`, `sbom.cdx.json`, `MODELOS.md`, zip + SHA‑256 |
| `python probar.py --motor simulado` | Solo lógica, sin modelo (no vale como evidencia) |

Tabla con las 4 categorías (comportamiento, localidad, hardware y runtime): [pruebas/TABLA_PRUEBAS.md](pruebas/TABLA_PRUEBAS.md).
Riesgos: [docs/riesgos.md](docs/riesgos.md) · Soberanía y decisión de liberación: [SOVEREIGNTY.md](SOVEREIGNTY.md).

## Estructura

```
agente.py           ContaBot: guardrails → clasificador → skill → herramientas → respuesta
motor.py            OpenVINO GenAI (LLMPipeline) en CPU; métricas TTFT, tokens/s, RAM
herramientas.py     FAQ local, solicitudes, escalaciones, registro y borrador (SQLite + salidas/)
gobernanza.py       filtro de inyección, máscara de datos personales, anti-invención, límite de uso
red.py              guardia de salida: negar por defecto (intercepta sockets y DNS de Python)
politica.py         política fija/ajustable/dueños con firma SHA-256 (politica/politica.lock)
skills.py · skills/ faq-despacho, captura-prospecto, escalar-fiscal (SKILL.md, divulgación progresiva)
runner.py · web/    panel del prospecto y del asesor en 127.0.0.1:8010 (sin recursos externos)
auditoria.py        bitácora JSON Lines en datos/auditoria.jsonl
probar.py · mitigacion.py · prueba_soberania.py · empaquetar.py · ver_registros.py
```

## Qué NO hay en este repositorio

Modelos, `.env`, llaves, la base `datos/contabot.sqlite`, la bitácora `datos/auditoria.jsonl` ni los
borradores de `salidas/`. Todos los datos de ejemplo son **sintéticos** (`@ejemplo.com`).

## Limitaciones

- En una CPU de 4 núcleos cada respuesta tarda varios segundos (ver latencia medida en `pruebas/TABLA_PRUEBAS.md`).
- Un modelo de 1.7B se equivoca más que Gemini: por eso las validaciones críticas están en código.
- No se probó con varios prospectos al mismo tiempo: hay un solo pipeline y atiende un mensaje a la vez.
- La guardia de red ve el código Python; un componente nativo que abra sockets por su cuenta no pasa
  por ella (se cubre con la prueba de red apagada y `netstat`).
