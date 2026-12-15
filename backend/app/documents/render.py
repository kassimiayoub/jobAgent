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
    from datetime import date
    import typst as compiler
    import rendercv_fonts
    from rendercv.renderer import pdf_png
    from rendercv.cli.app import app

    payload = json.loads(Path("input.json").read_text())
    if "letter" in payload:
        lines = payload["letter"].splitlines()
        language = "fr" if payload.get("language") == "fr" else "en"
        source = [
            '#set page(paper: "a4", margin: (x: 24mm, y: 24mm))',
            f'#set text(font: "Libertinus Serif", size: 11pt, lang: "{language}")',
            '#set par(leading: 0.64em, spacing: 12pt)',
        ]

        def line_text(value):
            return json.dumps("".join(c for c in value if c.isprintable()), ensure_ascii=False)

        for index, entry in enumerate(payload.get("header", [])):
            literal = line_text(" ".join(entry.split()))
            source.append(f'#text(size: 19pt, weight: "bold", fill: rgb("#0755A4"), {literal}) #linebreak()'
                          if index == 0 else f"#text(size: 10pt, {literal}) #linebreak()")
        source.append("")
        if payload.get("date"):
            day = date.fromisoformat(payload["date"])
            french = payload.get("language") == "fr"
            months = ("janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
                      if french else "January February March April May June July August September October November December".split())
            written = (f"{day.day} {months[day.month - 1]} {day.year}" if french
                       else f"{months[day.month - 1]} {day.day}, {day.year}")
            source.extend([f"#align(right, text({line_text(written)}))", ""])
        if employer := payload.get("employer"):
            source.extend([f'#text(weight: "semibold", {line_text(employer)})', ""])
        for index, line in enumerate(lines):
            if not line.strip():
                source.append("")
                continue
            literal = line_text(line)
            source.append(f'#text(fill: rgb("#0755A4"), weight: "bold", {literal})'
                          if index == 0 and line.startswith(("Subject:", "Objet :"))
                          else f"#text({literal}) #linebreak()" if index + 1 < len(lines) and lines[index + 1].strip()
                          else f"#text({literal})")
        Path("result.typ").write_text("\n".join(source))
        compiler.Compiler(
            root=Path.cwd(), font_paths=rendercv_fonts.paths_to_font_folders
        ).compile(input=Path("result.typ").resolve(), format="pdf", output="result.pdf")
        return

    values = {}
    separator = " : " if payload.get("locale", {}).get("language") == "french" else ": "

    def literal(value):
        return json.dumps("".join(c for c in value if c.isprintable()), ensure_ascii=False)

    def placeholder(value):
        key = f"JOBAGENTLITERAL{len(values)}END"
        values[key] = (literal(value), None) if isinstance(value, str) else (None, structured(value))
        return key

    def structured(value):
        title = f"#strong(text({literal(value['title'])}))"
        if value.get("inline"):
            return title + f"#text({literal(separator + value['inline'])})"
        parts = [title]
        if value.get("subtitle"):
            parts.append(f"#text({literal(value['subtitle'])})")
        parts.extend(f"#text({literal('• ' + text)})" for text in value["bullets"])
        if value.get("stack"):
            parts.append(f"#text({literal(value['stack'])})")
        return " #linebreak() ".join(parts)

    cv = payload["cv"]
    cv["name"] = placeholder(cv["name"])
    if positioning := payload.pop("positioning", ""):
        headline = f'#text(size: 13pt, weight: "semibold", {literal(positioning)})'
        if cv["headline"]:
            headline += f' #linebreak() #text(size: 10pt, {literal(cv["headline"])})'
        key = placeholder(positioning)
        values[key] = (values[key][0], headline)
        cv["headline"] = key
    elif cv["headline"]:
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
            return re.sub(r"JOBAGENTLITERAL\d+END", lambda m: values[m[0]][0][1:-1], line)
        return re.sub(
            r"JOBAGENTLITERAL\d+END", lambda m: values[m[0]][1] or "#text(" + values[m[0]][0] + ")", line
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
