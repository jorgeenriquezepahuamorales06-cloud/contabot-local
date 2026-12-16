# MODELOS · ContaBot Local v1.0.0

Los pesos **no** van en el repositorio ni en el paquete. Se descargan con el kit de la Práctica 0 o se
convierten con optimum-cli, y se verifican con la huella SHA-256 de esta tabla.

| Campo | Valor |
|---|---|
| Modelo base | [Qwen/Qwen3-1.7B](https://huggingface.co/Qwen/Qwen3-1.7B) · licencia Apache-2.0 |
| Versión OpenVINO usada | `Qwen3-1.7B-int4-ov` ([OpenVINO/Qwen3-1.7B-int4-ov](https://huggingface.co/OpenVINO/Qwen3-1.7B-int4-ov)) |
| Ruta en este equipo | `D:\Intel Bloque 5 Proyecto Integrador\IA\unidad5\ovms\models\OpenVINO\Qwen3-1.7B-int4-ov` |
| Compresión | INT4 simétrico, group size 128, ratio 1.0 (NNCF vía optimum-cli) |
| Runtime | OpenVINO GenAI (`LLMPipeline`) en CPU |

| Archivo | Tamaño | SHA-256 |
|---|---|---|
| openvino_model.bin | 1,127.0 MB | `2f15d719cab2e475444ff84d77d432ecf757e0ec5b93dc1b48710802f96ef34f` |
| openvino_model.xml | 2.7 MB | `8d5e2cd13e046009835c488c2005d8f477ae8a0302e3e999cbd430ba0af9af19` |

Conversión propia (equivalente):
```
optimum-cli export openvino -m Qwen/Qwen3-1.7B --task text-generation-with-past --weight-format int4 --sym --ratio 1.0 --group-size 128 qwen3-1.7b-int4-mio
```
Verificar en PowerShell: `Get-FileHash <carpeta>\openvino_model.bin -Algorithm SHA256`
