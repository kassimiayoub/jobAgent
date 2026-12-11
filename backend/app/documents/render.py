import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile


async def render_pdf(payload, root):
    with tempfile.TemporaryDirectory(dir=root) as folder:
        work = Path(folder)
        (work / "input.json").write_text(
            json.dumps(payload, ensure_ascii=False), encoding="utf-8"
        )
        proc = await asyncio.create_subprocess_exec(
            sys.executable,
            str(Path(__file__).resolve()),
            cwd=work,
            env={**os.environ, "RAYON_NUM_THREADS": "1"},
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            async with asyncio.timeout(30):
                status = await proc.wait()
            pdf = work / "result.pdf"
            if status or not pdf.is_file() or pdf.stat().st_size > 5 * 1024 * 1024:
                raise ValueError("RenderCV did not produce a valid PDF")
            return pdf.read_bytes()
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()


def worker():
    import re
    import typst as compiler
    import rendercv_fonts
    from rendercv.renderer import pdf_png
    from rendercv.cli.app import app

    payload = json.loads(Path("input.json").read_text())
    values = {}

    def placeholder(value):
        key = f"JOBAGENTLITERAL{len(values)}END"
        # Typst string arguments confine verified text to printable content.
        clean = "".join(c for c in value if c.isprintable())
        values[key] = json.dumps(clean, ensure_ascii=False)
        return key

    cv = payload["cv"]
    cv["name"] = placeholder(cv["name"])
    if cv["headline"]:
        cv["headline"] = placeholder(cv["headline"])
    cv["sections"] = {
        label: [placeholder(item) for item in items]
        for label, items in cv["sections"].items()
    }
    source = Path("cv.yaml")
    source.write_text(json.dumps(payload, ensure_ascii=False))
    app(
        [
            "render",
            "cv.yaml",
            "--typst-path",
            "result.typ",
            "--dont-generate-markdown",
            "--dont-generate-pdf",
            "--dont-generate-png",
        ],
        standalone_mode=False,
    )
    typst = Path("result.typ")

    def substitute(line):
        if line.lstrip().startswith(('name: "', 'title: "')):
            return re.sub(r"JOBAGENTLITERAL\d+END", lambda m: values[m[0]][1:-1], line)
        return re.sub(
            r"JOBAGENTLITERAL\d+END", lambda m: "#text(" + values[m[0]] + ")", line
        )

    markup = "".join(
        substitute(line) for line in typst.read_text().splitlines(keepends=True)
    )
    # Use RenderCV’s bundled layout without the optional network icon package.
    markup = markup.replace(
        '#import "@preview/rendercv:0.3.0": *', '#import "layout.typ": *'
    )
    typst.write_text(markup)
    layout = Path(pdf_png.__file__).with_name("rendercv_typst") / "lib.typ"
    Path("layout.typ").write_text(
        layout.read_text().replace(
            '#import "@preview/fontawesome:0.6.0": fa-icon',
            "#let fa-icon(name, size: 1em) = []",
        )
    )
    compiler.Compiler(
        root=Path.cwd(), font_paths=rendercv_fonts.paths_to_font_folders
    ).compile(input=typst.resolve(), format="pdf", output="result.pdf")


if __name__ == "__main__":
    worker()
