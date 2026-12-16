r"""Empaqueta ContaBot Local con su SBOM (adaptado de la práctica 5.3).

Genera (en la raíz del proyecto y en dist\):
  requirements.lock            versiones exactas SOLO de lo que necesita ContaBot (no todo el entorno)
  sbom.cdx.json                lista de materiales en formato CycloneDX 1.5: librerías, modelo, skills, política
  MODELOS.md                   de dónde viene el modelo y su huella SHA-256 (los pesos NO van en el paquete)
  dist\contabot_local_v<ver>.zip (+ .sha256)   el paquete y su checksum

Y revisa que el paquete NO lleve .env, bases SQLite, bitácoras, borradores ni pesos del modelo.

Uso:
    python empaquetar.py                          # versión 1.0.0
    python empaquetar.py --verificar dist\contabot_local_v1.0.0.zip   # compara el SHA-256
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import re
import sys
import uuid
import zipfile
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

from config import DATOS, RAIZ, VERSION

DIST = RAIZ / "dist"
FUERA_CARPETAS = {".git", ".venv", "venv", "dist", "__pycache__", "evidencias", ".idea", ".vscode"}
FUERA_ARCHIVOS = {".env"}
FUERA_EXT = {".pyc", ".sqlite", ".jsonl", ".bin", ".onnx", ".safetensors", ".zip"}
SECRETOS = re.compile(r"(GOOGLE_API_KEY|GEMINI|SUPABASE_(KEY|URL)|SMTP_PASS|TELEGRAM_TOKEN|LANGSMITH_API_KEY|sk-[A-Za-z0-9]{20,})\s*=\s*\S{8,}")


def sha256(ruta: Path) -> str:
    h = hashlib.sha256()
    with ruta.open("rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def huella_modelo(carpeta: Path) -> dict:
    """SHA-256 de los archivos del modelo (con caché: el .bin pesa ~1 GB)."""
    cache_archivo = DATOS / "huellas_modelo.json"
    cache = json.loads(cache_archivo.read_text(encoding="utf-8")) if cache_archivo.exists() else {}
    resultado = {}
    for nombre in ("openvino_model.bin", "openvino_model.xml"):
        p = carpeta / nombre
        if not p.exists():
            continue
        clave = f"{p}|{p.stat().st_size}|{int(p.stat().st_mtime)}"
        if clave not in cache:
            print(f"  calculando SHA-256 de {nombre} ({p.stat().st_size / 1024 ** 3:.2f} GB)...")
            cache[clave] = sha256(p)
        resultado[nombre] = {"sha256": cache[clave], "bytes": p.stat().st_size}
    cache_archivo.write_text(json.dumps(cache, indent=2), encoding="utf-8")
    return resultado


def _nombre(req: str) -> str:
    return re.split(r"[\s<>=!~;\[(]", req.strip(), maxsplit=1)[0].lower().replace("_", "-")


def dependencias() -> list[tuple[str, str, str]]:
    """Cierre transitivo de requirements.txt usando los metadatos instalados."""
    try:
        from packaging.markers import default_environment
        from packaging.requirements import Requirement
        entorno = default_environment()
    except ImportError:
        Requirement, entorno = None, None
    pendientes = [_nombre(l) for l in (RAIZ / "requirements.txt").read_text(encoding="utf-8").splitlines()
                  if l.strip() and not l.startswith("#")]
    vistos: dict[str, tuple[str, str, str]] = {}
    while pendientes:
        n = pendientes.pop()
        if n in vistos:
            continue
        try:
            dist = metadata.distribution(n)
        except metadata.PackageNotFoundError:
            print(f"  [AVISO] {n} no está instalado en este entorno")
            continue
        meta = dist.metadata
        licencia = meta.get("License-Expression") or (meta.get("License") or "").split("\n")[0][:60] or next(
            (c.split("::")[-1].strip() for c in meta.get_all("Classifier") or [] if c.startswith("License ::")), "")
        vistos[n] = (meta["Name"], dist.version, licencia)
        for req in dist.requires or []:
            if Requirement:
                r = Requirement(req)
                if r.marker and not r.marker.evaluate({**entorno, "extra": ""}):
                    continue
                pendientes.append(r.name.lower().replace("_", "-"))
            elif "extra ==" not in req:
                pendientes.append(_nombre(req))
    return sorted(vistos.values(), key=lambda x: x[0].lower())


def archivos_del_paquete() -> list[Path]:
    lista = []
    for p in sorted(RAIZ.rglob("*")):
        rel = p.relative_to(RAIZ)
        if p.is_dir() or FUERA_CARPETAS & set(rel.parts) or p.name in FUERA_ARCHIVOS or p.suffix in FUERA_EXT:
            continue
        if rel.parts[0] == "salidas" or (rel.parts[0] == "datos" and p.name != "faq.csv"):
            continue
        lista.append(p)
    return lista


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default=VERSION)
    ap.add_argument("--verificar", metavar="ZIP", help="calcula el SHA-256 de un zip y lo compara con su .sha256")
    args = ap.parse_args()

    if args.verificar:
        z = Path(args.verificar)
        calculado = sha256(z)
        esperado_archivo = z.with_name(z.name + ".sha256")
        esperado = esperado_archivo.read_text(encoding="utf-8").split()[0] if esperado_archivo.exists() else None
        print(f"SHA-256 calculado: {calculado}")
        if esperado:
            print(f"SHA-256 esperado : {esperado}  ->  {'COINCIDE' if esperado.lower() == calculado else 'NO COINCIDE'}")
        return 0 if (esperado is None or esperado.lower() == calculado) else 1

    from politica import Politica
    import skills as S
    pol = Politica()   # no se empaqueta una política inválida o sin firma
    DIST.mkdir(exist_ok=True)
    print(f"\n=== Empaquetando ContaBot Local v{args.version} ===\n")

    libs = dependencias()
    lock = (f"# ContaBot Local v{args.version} · Python {platform.python_version()} · {platform.system()} "
            f"{platform.release()} · {datetime.now():%Y-%m-%d}\n# Generado por empaquetar.py: cierre de requirements.txt\n"
            + "\n".join(f"{n}=={v}" for n, v, _ in libs) + "\n")
    (RAIZ / "requirements.lock").write_text(lock, encoding="utf-8")
    print(f"[OK] requirements.lock: {len(libs)} librerías con versión exacta")

    carpeta_modelo = pol.ruta_modelo()
    huellas = huella_modelo(carpeta_modelo) if carpeta_modelo.exists() else {}
    nombre_modelo = carpeta_modelo.name
    modelo = {"type": "machine-learning-model", "name": nombre_modelo, "version": "int4-sym-g128",
              "supplier": {"name": "Qwen (Alibaba Cloud); conversión OpenVINO"},
              "licenses": [{"license": {"id": "Apache-2.0"}}],
              "externalReferences": [{"type": "distribution", "url": "https://huggingface.co/Qwen/Qwen3-1.7B"},
                                     {"type": "distribution", "url": "https://huggingface.co/OpenVINO/Qwen3-1.7B-int4-ov"}],
              "hashes": [{"alg": "SHA-256", "content": v["sha256"]} for v in huellas.values()]}
    bib = S.Biblioteca(pol)
    componentes = [{"type": "library", "name": n, "version": v, "purl": f"pkg:pypi/{n.lower()}@{v}",
                    **({"licenses": [{"license": {"name": l}}]} if l else {})} for n, v, l in libs]
    componentes.append(modelo)
    componentes += [{"type": "file", "name": f"skills/{s.nombre}/SKILL.md", "version": str(s.meta.get("version")),
                     "hashes": [{"alg": "SHA-256", "content": sha256(s.carpeta / "SKILL.md")}]}
                    for s in bib.por_intencion.values()]
    for archivo in ("politica/politica.yaml", "politica/politica.lock", "datos/faq.csv"):
        componentes.append({"type": "file" if not archivo.endswith(".csv") else "data", "name": archivo,
                            "hashes": [{"alg": "SHA-256", "content": sha256(RAIZ / archivo)}]})
    sbom = {"bomFormat": "CycloneDX", "specVersion": "1.5", "serialNumber": f"urn:uuid:{uuid.uuid4()}", "version": 1,
            "metadata": {"timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                         "tools": [{"name": "empaquetar.py (ContaBot Local)"}],
                         "component": {"type": "application", "name": "contabot-local", "version": args.version},
                         "properties": [{"name": "python", "value": platform.python_version()},
                                        {"name": "sistema_operativo", "value": f"{platform.system()} {platform.release()}"},
                                        {"name": "dispositivo", "value": str(pol.ajustables["dispositivo"])},
                                        {"name": "no_cubre", "value": "sistema operativo, drivers y hardware"}]},
            "components": componentes}
    texto_sbom = json.dumps(sbom, ensure_ascii=False, indent=2)
    (RAIZ / "sbom.cdx.json").write_text(texto_sbom, encoding="utf-8")
    print(f"[OK] sbom.cdx.json: {len(libs)} librerías, 1 modelo, {len(bib.por_intencion)} skills, política y FAQ")

    filas_hash = "\n".join(f"| {n} | {v['bytes'] / 1024 ** 2:,.1f} MB | `{v['sha256']}` |" for n, v in huellas.items()) \
        or "| (modelo no encontrado en este equipo: corre empaquetar.py donde esté el kit) | | |"
    md = f"""# MODELOS · ContaBot Local v{args.version}

Los pesos **no** van en el repositorio ni en el paquete. Se descargan con el kit de la Práctica 0 o se
convierten con optimum-cli, y se verifican con la huella SHA-256 de esta tabla.

| Campo | Valor |
|---|---|
| Modelo base | [Qwen/Qwen3-1.7B](https://huggingface.co/Qwen/Qwen3-1.7B) · licencia Apache-2.0 |
| Versión OpenVINO usada | `{nombre_modelo}` ([OpenVINO/Qwen3-1.7B-int4-ov](https://huggingface.co/OpenVINO/Qwen3-1.7B-int4-ov)) |
| Ruta en este equipo | `{carpeta_modelo}` |
| Compresión | INT4 simétrico, group size 128, ratio 1.0 (NNCF vía optimum-cli) |
| Runtime | OpenVINO GenAI (`LLMPipeline`) en {pol.ajustables['dispositivo']} |

| Archivo | Tamaño | SHA-256 |
|---|---|---|
{filas_hash}

Conversión propia (equivalente):
```
optimum-cli export openvino -m Qwen/Qwen3-1.7B --task text-generation-with-past --weight-format int4 --sym --ratio 1.0 --group-size 128 qwen3-1.7b-int4-mio
```
Verificar en PowerShell: `Get-FileHash <carpeta>\\openvino_model.bin -Algorithm SHA256`
"""
    (RAIZ / "MODELOS.md").write_text(md, encoding="utf-8")
    print(f"[OK] MODELOS.md: {len(huellas)} archivo(s) del modelo con huella")

    destino = DIST / f"contabot_local_v{args.version}.zip"
    raiz_zip = f"contabot_local_v{args.version}"
    archivos = archivos_del_paquete()
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        for p in archivos:
            z.write(p, f"{raiz_zip}/{p.relative_to(RAIZ).as_posix()}")
        z.writestr(f"{raiz_zip}/salidas/LEEME.txt", "Aquí quedan los borradores de bienvenida (no se distribuyen).\n")
    checksum = sha256(destino)
    (DIST / f"{destino.name}.sha256").write_text(f"{checksum}  {destino.name}\n", encoding="utf-8")
    print(f"[OK] {destino.relative_to(RAIZ)} ({destino.stat().st_size / 1024:.0f} KB, {len(archivos)} archivos)")
    print(f"[OK] SHA-256: {checksum}")

    print("\nRevisando el paquete...")
    problemas = []
    with zipfile.ZipFile(destino) as z:
        for n in z.namelist():
            if n.endswith(("/.env", ".sqlite", ".jsonl", ".bin")) or "/salidas/bienvenida" in n:
                problemas.append(f"{n}: no debe distribuirse")
            if n.endswith((".py", ".md", ".txt", ".yaml", ".json", ".lock", ".csv", ".html")):
                texto = z.read(n).decode("utf-8", errors="ignore")
                if SECRETOS.search(texto):
                    problemas.append(f"{n}: parece contener una llave o secreto")
                if n.endswith("pruebas/casos.csv"):
                    continue   # casos de prueba: datos sintéticos a propósito (correos mal escritos, RFC falsos)
                for correo in re.findall(r"[\w.+-]+@[A-Za-z][\w-]*\.[A-Za-z]{2,}", texto):
                    if not correo.endswith(("@ejemplo.com", "@dominio.com")):
                        problemas.append(f"{n}: correo que no es de ejemplo ({correo[:3]}***)")
    revisiones = [("Política válida y firmada", True),
                  ("requirements.lock con versiones exactas", all("==" in l for l in lock.splitlines() if l and not l.startswith("#"))),
                  ("SBOM CycloneDX con librerías y modelo", bool(libs)),
                  ("Modelo con huella SHA-256", bool(huellas)),
                  ("Sin .env, bases, bitácoras, borradores, pesos ni correos reales", not problemas)]
    for texto, ok in revisiones:
        print(f"  [{'OK' if ok else 'FALLA'}] {texto}")
    for p in problemas[:10]:
        print(f"      - {p}")
    print(f"\nPublica el zip como Release y pega en el README: SHA-256 {checksum}\nSiguiente: python prueba_soberania.py\n")
    return 0 if not problemas else 1


if __name__ == "__main__":
    sys.exit(main())
