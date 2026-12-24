"""Escribe las láminas en docs/plano y, si hay un navegador, un PDF para imprimir."""

from __future__ import annotations

import html
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from ..config import RAIZ
from ..hardware.pines import CABLES
from .laminas import todas

DESTINO = RAIZ / "docs" / "plano"
MANUAL_MD = RAIZ / "docs" / "MANUAL-DE-MONTAJE.md"
FUENTES = RAIZ / "acceso" / "web" / "estatico" / "fuentes"
NAVEGADORES = ("chromium", "chromium-browser", "google-chrome", "chrome", "msedge",
               r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
               r"C:\Program Files\Google\Chrome\Application\chrome.exe")  # fmt: skip
REPOSITORIO = "https://github.com/axl-zero/Reconocimiento-de-matriculas-y-barrera-automatica"
MANUAL = """
@page { size: A3 landscape; margin: 0 } @page manual { size: A4 portrait; margin: 18mm 17mm }
body { margin: 0; font: 10.5pt/1.5 Barlow, sans-serif; color: #1a2125 }
.lamina { width: 420mm; height: 296.5mm; page-break-after: always; overflow: hidden } .lamina svg { width: 100%; height: 100% }
article { page: manual } h1 { font-size: 22pt; line-height: 1.15; margin: 0 0 6mm }
h2 { font-size: 15pt; margin: 9mm 0 2mm; break-after: avoid } h3 { font-size: 12pt; margin: 6mm 0 1mm; break-after: avoid }
table { border-collapse: collapse; width: 100%; font-size: 9pt; margin: 3mm 0 } tr { break-inside: avoid }
th, td { border: .25mm solid #b9c2c5; padding: 1.2mm 2mm; text-align: left; vertical-align: top } th { background: #eef1f1 }
code, pre { font-family: Consolas, monospace; font-size: 9pt } pre { background: #f2f5f5; padding: 3mm; white-space: pre-wrap; break-inside: avoid }
img { max-width: 100% } a { color: inherit } blockquote { margin: 3mm 0; padding: 2mm 4mm; background: #fbeed0; border-left: 1mm solid #d9a900 }
blockquote p { margin: 0 } .casilla { list-style: none; position: relative }
.casilla::before { content: ""; position: absolute; left: -6mm; top: 1mm; width: 3mm; height: 3mm; border: .3mm solid #1a2125 }
"""


def tabla_de_cables() -> str:
    filas = ["| Cable | Pin | Función | Color | Va a | Detalle |", "|---|---:|---|---|---|---|"]
    for c in sorted(CABLES, key=lambda c: int(c.numero[1:])):
        filas.append(f"| {c.numero} | {c.pin} | {c.funcion} | {c.color} | {c.componente}: {c.terminal} | {c.detalle} |")
    return "\n".join(filas)


def _actualizar_manual() -> None:
    antes, resto = MANUAL_MD.read_text(encoding="utf-8").split("<!-- cables:inicio -->")
    despues = resto.split("<!-- cables:fin -->")[1]
    MANUAL_MD.write_text(
        f"{antes}<!-- cables:inicio -->\n{tabla_de_cables()}\n<!-- cables:fin -->{despues}",
        encoding="utf-8",
        newline="\n",
    )


def generar(con_pdf: bool = True, decir=print) -> int:
    DESTINO.mkdir(parents=True, exist_ok=True)
    laminas = todas()
    for nombre, lamina in laminas.items():
        (DESTINO / f"{nombre}.svg").write_text(lamina.svg(), encoding="utf-8", newline="\n")
        decir(f"docs/plano/{nombre}.svg")
    _actualizar_manual()
    decir("Tabla de cables de docs/MANUAL-DE-MONTAJE.md")
    if con_pdf:
        navegador = next((n for n in NAVEGADORES if shutil.which(n) or Path(n).exists()), None)
        if not navegador:
            decir("No encontré Chrome, Edge ni Chromium: el PDF no se generó.")
            return 1
        _pdf([lamina.svg() for lamina in laminas.values()], navegador)
        decir("docs/plano/planos-y-manual.pdf")
    return 0


def _pdf(svgs: list[str], navegador: str) -> None:
    import markdown

    manual = MANUAL_MD.read_text(encoding="utf-8")
    cuerpo = markdown.markdown(manual, extensions=["tables", "fenced_code"])
    cuerpo = cuerpo.replace('src="', f'src="{RAIZ.as_uri()}/docs/').replace("<li>[ ] ", '<li class="casilla">')
    # Un enlace relativo se guardaría en el PDF como una ruta de este equipo.
    cuerpo = re.sub(r'href="(?!https?:|#)', f'href="{REPOSITORIO}/blob/main/docs/', cuerpo)
    caras = "".join(
        f"@font-face {{ font-family: Barlow; font-weight: {peso}; src: url({(FUENTES / archivo).as_uri()}) }}"
        for peso, archivo in ((400, "Barlow-Regular.ttf"), (500, "Barlow-Medium.ttf"), (600, "Barlow-SemiBold.ttf"))
    )
    hojas = "".join(f'<section class="lamina">{svg}</section>' for svg in svgs)
    pagina = (f'<!doctype html><html lang="es"><meta charset="utf-8"><title>{html.escape("Planos y manual de montaje")}</title>'
              f"<style>{caras}{MANUAL}</style>{hojas}<article>{cuerpo}</article></html>")  # fmt: skip
    # En Windows, el navegador puede tardar en soltar su perfil temporal.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as carpeta:
        origen = Path(carpeta) / "planos.html"
        origen.write_text(pagina, encoding="utf-8")
        subprocess.run(
            [navegador, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--user-data-dir={carpeta}/perfil",
             f"--print-to-pdf={DESTINO / 'planos-y-manual.pdf'}", origen.as_uri()],
            check=True, capture_output=True, timeout=90,
        )  # fmt: skip
