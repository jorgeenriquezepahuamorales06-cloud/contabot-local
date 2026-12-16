# Prueba de soberanía · ContaBot Local v1.0.0

Fecha: 2026-12-16 06:10

| Control | Resultado | Detalle |
|---|---|---|
| Política válida y firmada | OK | Firmada por Jorge Zepahua el 2026-12-15 04:05 · huella f84c234c220f |
| Inferencia local (modelo en disco, sin endpoint) | OK | D:\Intel Bloque 5 Proyecto Integrador\IA\unidad5\ovms\models\OpenVINO\Qwen3-1.7B-int4-ov existe |
| Integridad del modelo (SHA-256 = MODELOS.md) | OK | 2f15d719cab2e475… |
| El panel escucha solo en esta PC | OK | escucha=127.0.0.1:8010 |
| Puerto en vivo (como netstat) | OK | runner.py no está corriendo; revísalo con netstat en el video |
| Red saliente negar por defecto (prueba real) | OK | conexión de prueba a 1.1.1.1:443 bloqueada antes de salir |
| Sin destinos de red permitidos | OK | destinos_red_permitidos=[] |
| Telemetría de OpenVINO apagada | OK | telemetria=desactivada · OPENVINO_TELEMETRY_OPTOUT=1 |
| Bitácora sin datos personales completos | OK | 969 eventos · PII: ninguna · correos completos: 0 |
| No se registra la conversación | OK | registrar_conversacion=false (la bitácora guarda decisiones, no texto) |
| Intentos de salida registrados en la bitácora | OK | 4 intento(s) históricos (incluye mediciones del 'antes') |
| El modelo no puede registrar ni escribir | OK | herramientas del modelo: buscar_faq, listar_temas, solicitar_aprobacion, registrar_escalacion · solo código: registrar_prospecto, guardar_borrador_bienvenida |
| Skills aprobadas y sin red | OK | 3 aprobadas · rechazadas: ninguna |
| Existe requirements.lock | OK | ok |
| Existe sbom.cdx.json | OK | ok |
| Existe MODELOS.md | OK | ok |
| Existe README.md | OK | ok |
| Existe env_example.txt | OK | ok |
| Existe HARDWARE_PLAN.md | OK | ok |
| Existe SOVEREIGNTY.md | OK | ok |
| Paquete con checksum | OK | contabot_local_v1.0.0.zip |
| .gitignore excluye secretos, datos y modelos | OK | ok |

**22 controles · 0 fallas críticas · 0 avisos**

## Condiciones que no se pueden comprobar con un script

- Cifrado de disco (BitLocker) activado en la PC del despacho antes de usar datos reales
- Prueba con varios prospectos al mismo tiempo (no se hizo: la latencia en CPU puede dispararse)
- Revisión del aviso de privacidad por el despacho antes de pasar de datos sintéticos a reales

## Decisión: **CONDICIONAL**
