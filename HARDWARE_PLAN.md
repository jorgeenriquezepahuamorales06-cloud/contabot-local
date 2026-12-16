# HARDWARE_PLAN · ContaBot Local

> Todo lo que dice **medido** salió de esta PC el 2026-12-16 con `probar.py --repeticiones 3`
> (`evidencias/resumen_completo.md`), `mitigacion.py`, la Práctica 0 (`4_verificar.py`) y pruebas
> directas de OpenVINO. Lo que dice **calculado** es estimación, no medición.

## 1. Equipo objetivo (la PC del despacho)

| Componente | Valor | Comentario |
|---|---|---|
| CPU | AMD Ryzen 5 3400G · 4 núcleos / 8 hilos · AVX2 | OpenVINO corre en CPU x86‑64 con AVX2 |
| RAM | 29.9 GB | Holgura amplia para un modelo de 1.7B |
| GPU | AMD Radeon Vega 11 integrada (OpenVINO la ve como `GPU: gfx902 (iGPU)`) | **Detectada pero no usable para el LLM** (ver 1.1) |
| NPU | No tiene | `4_verificar.py`: "NPU no detectado" |
| Sistema | Windows 10 Pro 19045 · Python 3.13.17 · OpenVINO 2026.5.1 | Práctica 0 en estado LISTO |

### 1.1 ¿CPU o GPU? (medido)

| Prueba | CPU | GPU Vega (gfx902) |
|---|---|---|
| OpenVINO la lista en `available_devices` | ✅ | ✅ (vía OpenCL; capacidades FP32/FP16, sin INT8) |
| Compilar y correr un modelo mínimo (suma) | ✅ | ✅ 0.6–0.9 s |
| `LLMPipeline` Qwen3‑0.6B INT4 | ✅ | ❌ el proceso se cierra (código 139, falla de segmento) |
| `LLMPipeline` Qwen3‑1.7B INT4 | ✅ carga 4.1 s | ❌ el proceso se cierra (código 139) |

**Dispositivo elegido: CPU.** La GPU existe y OpenVINO la detecta, pero su plugin GPU está hecho y
validado para GPU Intel; con la Vega el LLM no llega a cargar. GPU o NPU quedan como opción en una PC
con Intel Core Ultra: se cambia `dispositivo` en `politica.yaml`, sin tocar código.

## 2. Modelo

| Campo | Valor |
|---|---|
| Modelo | [Qwen/Qwen3‑1.7B](https://huggingface.co/Qwen/Qwen3-1.7B) · Apache‑2.0 · ~1.7 mil millones de parámetros · contexto 32K |
| Formato | `OpenVINO/Qwen3-1.7B-int4-ov` (INT4 ya convertido, descargado en la Práctica 0) · huella en `MODELOS.md` |
| Tamaño INT4 | **1.2 GB en disco** (medido; `openvino_model.bin` = 1.10 GB) |
| Tamaño original BF16 | ≈ 3.4 GB (calculado: 1.7e9 × 2 bytes) → INT4 es ~2.8× más chico |
| Compresión medida (Qwen3‑0.6B, Práctica 0) | original 1.41 GB → FP16 1.13 → INT8 0.58 → **INT4 0.42 GB** (3.4× menos) |
| Por qué 1.7B y no 0.6B | Mismos 20 casos con el 0.6B INT4 (`evidencias/resumen_modelo_0.6b.md`): **18/20**, 18.2 tok/s, p50 5.6 s, RAM 1.9 GB. Es ~2.6× más rápido, pero **falla N3**: contesta una pregunta de ISR con la FAQ en vez de pasarla a un contador. Ese es el error más caro del negocio (asesoría fiscal sin contador), por eso se queda el 1.7B. También falla L2 (no menciona el correo inválido). |
| Por qué no 8B | Cabe en RAM (~4.5 GB INT4), pero en esta CPU sería ~4× más lento que el 1.7B, que ya tarda ~8 s por caso. |

## 3. Memoria: estimación y medición

```
Pesos INT4      = 1.7e9 parámetros × 4 bits ÷ 8         ≈ 0.85 GB  (+ embeddings → 1.2 GB en disco, medido)
Caché KV        = 2 × 28 capas × 8 cabezas KV × 128 × 2 bytes ≈ 112 KB por token
                  → prompt de ~600 tokens + 256 de salida ≈ 0.1 GB por conversación
Caché de prefijo= 2 GB reservados (cache_size=2 en motor.py)
Runtime + app   ≈ 0.5 GB (OpenVINO, Python, FastAPI)
TOTAL estimado  ≈ 2–4 GB
Presupuesto     = 75 % de 29.9 GB ≈ 22 GB  →  CABE con holgura de ~7×
MEDIDO          = RAM del proceso (pico) 3.2 GB en los 60 casos (resumen_completo.md)
```

## 4. Runtime

| Opción | Elegida | Por qué (medido en esta PC) |
|---|---|---|
| **OpenVINO GenAI** (`LLMPipeline` dentro del proceso) | ✅ | Una sola app y una sola PC: sin servidor ni puerto extra; el texto del prospecto ni siquiera viaja por localhost. Con el 1.7B INT4 genera a **7.7 tokens/s** en ContaBot. |
| OVMS (Docker, API compatible con OpenAI en 127.0.0.1:8000) | ❌ | Mismo modelo 1.7B INT4 en la Práctica 0: **2.3–2.6 tokens/s** (≈ 3× más lento). En Docker para Windows corre en CPU dentro de una VM y agrega un servicio que vigilar. Tendría sentido si varias PCs compartieran un servidor. |

Configuración de generación: `do_sample=False` (reproducible), `enable_thinking=False` (sin bloque de
razonamiento: menos tokens), `max_new_tokens=256`, `repetition_penalty=1.1`.

### 4.1 Optimización medida: caché de prefijo

Cada mensaje llama al modelo dos veces con prompts largos y fijos (clasificador ~300 tokens, skill ~600).
Sin caché, la CPU reprocesaba esas instrucciones en cada llamada.

| Configuración | Tiempo a la primera palabra (TTFT) | Latencia por caso |
|---|---|---|
| Sin caché (primera prueba) | 5–14 s | ~20 s (N1, N2) |
| `enable_prefix_caching=True` + precalentado al arrancar | **0.2–0.5 s** | **8.0 s (p50)** |

También se probaron, sin mejora: `PERFORMANCE_HINT=LATENCY`, desactivar la cuantización dinámica
(peor: 1.5 s vs 0.8 s) y `CACHE_DIR`. Costo: el arranque tarda ~44 s más porque precalienta los 4 prompts fijos.

## 5. Rendimiento medido (esta PC)

| Métrica | Valor | Fuente |
|---|---|---|
| Carga del modelo | **4.0–5.3 s** (+ 43–44 s de precalentado de la caché; arranque total 49.5 s) | `resumen_completo.json`, banner de `runner.py` |
| TTFT promedio | **758 ms** (0.2–0.5 s con caché; los picos son la primera vez que entra un historial nuevo) | `evidencias/resumen_completo.md` |
| Tokens/s promedio | **7.7** | `evidencias/resumen_completo.md` |
| Latencia por caso p50 / p95 | **8.0 s / 15.7 s** (p95 = capturas de varios turnos) | `evidencias/resumen_completo.md` |
| RAM del proceso (pico) | **3.2 GB** | `evidencias/resumen_completo.md` |
| Uso de CPU al generar | **57 % promedio, 66 % pico** (todo el sistema). OpenVINO usa los 4 núcleos físicos; los 4 hilos extra casi no ayudan en inferencia, por eso no llega al 100 % | psutil durante una respuesta FAQ; en el video, Administrador de tareas |

## 6. Opción en la nube o en servidor (si no cabe o si crece)

- **Recepción con laptops de 8 GB o varias sucursales:** OVMS en un servidor del despacho (o una VM
  con Intel Xeon y AMX), escuchando solo dentro de la VPN, con el mismo modelo INT4. El agente cambia
  de motor sin cambiar sus herramientas. Costo: una VM de 4 vCPU / 16 GB.
- **PC con Intel Core Ultra:** mismo paquete con `dispositivo: GPU` o `NPU` en `politica.yaml`.
- **Condición para usar nube:** seudonimizar antes de enviar (la máscara de `gobernanza.py` ya existe),
  región en México o con contrato de tratamiento de datos, y la telemetría del proveedor apagada.

## 7. Limitaciones declaradas

- ~8 s por respuesta (hasta ~16 s en capturas largas) en una CPU de 4 núcleos: aceptable para un primer
  contacto, no para chat en tiempo real con muchos usuarios.
- Un solo pipeline: atiende un mensaje a la vez (no se probó concurrencia).
- La Vega 11 no se aprovecha: OpenVINO la detecta, pero el LLM se cae al cargar en GPU.
- El arranque tarda ~48 s por el precalentado de la caché.
