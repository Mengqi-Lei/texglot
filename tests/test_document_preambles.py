"""Document setup must not change package catcodes or included preambles."""

import pytest
from pypdf import PdfReader

from app.compiler import (
    PIXEL_COMPATIBILITY,
    TECTONIC_FONT_COMPATIBILITY,
    XETEX_COMPATIBILITY,
    compile_pdf,
    find_compiler,
    prepare_engine_sources,
)

PACKAGE = r"""\NeedsTeXFormat{LaTeX2e}
\ProvidesPackage{diagnostic}
\typeout{Set a title before \string\begin{document}}
\newcommand{\diagnostic@heading}{Package heading retained.}
\newcommand{\diagnosticheading}{\diagnostic@heading}
\newcommand{\diagnosticrule}{\rule{10px}{1pt}}
"""


@pytest.mark.parametrize("engine", ["tectonic", "xelatex"])
@pytest.mark.parametrize("main", [None, "main.tex"])
@pytest.mark.parametrize("suffix", [".sty", ".cls", ".cfg", ".def", ".clo", ".fd"])
def test_package_diagnostics_do_not_receive_document_setup(
    tmp_path, engine, main, suffix
):
    document = tmp_path / "main.tex"
    document.write_text(
        r"\documentclass{article}\begin{document}Paper.\end{document}",
        encoding="utf-8",
    )
    package = tmp_path / ("diagnostic" + suffix)
    package.write_text(PACKAGE + r"\pdfinfo{/Title (Example)}", encoding="utf-8")

    prepare_engine_sources(tmp_path, engine, main=main)

    prepared = document.read_text(encoding="utf-8")
    assert XETEX_COMPATIBILITY in prepared
    assert PIXEL_COMPATIBILITY in prepared
    adapted = package.read_text(encoding="utf-8")
    assert adapted == PACKAGE.replace("10px", r"10\pdfpxdimen")
    before = {path: path.read_bytes() for path in (document, package)}
    prepare_engine_sources(tmp_path, engine, main=main)
    assert {path: path.read_bytes() for path in before} == before


@pytest.mark.parametrize("suffix", [".tex", ".ltx"])
def test_document_setup_without_selected_main(tmp_path, suffix):
    document = tmp_path / ("paper" + suffix)
    document.write_text(
        r"\documentclass{article}\begin{document}\rule{10px}{1pt}\end{document}",
        encoding="utf-8",
    )
    prepare_engine_sources(tmp_path, "tectonic")
    prepared = document.read_text(encoding="utf-8")
    assert XETEX_COMPATIBILITY in prepared
    assert TECTONIC_FONT_COMPATIBILITY in prepared
    assert PIXEL_COMPATIBILITY in prepared


def test_selected_main_excludes_included_sources_and_standalone_children(tmp_path):
    main = tmp_path / "main.tex"
    main.write_text(
        r"\documentclass{article}\begin{document}Paper.\end{document}",
        encoding="utf-8",
    )
    sources = {
        "body.tex": r"\typeout{Before \string\begin{document}}\rule{10px}{1pt}",
        "figure.tex": r"\documentclass{standalone}\begin{document}Figure.\end{document}",
    }
    for name, text in sources.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    prepare_engine_sources(tmp_path, "tectonic", main="main.tex")
    assert PIXEL_COMPATIBILITY in main.read_text(encoding="utf-8")
    for name, text in sources.items():
        assert (tmp_path / name).read_text(encoding="utf-8") == text.replace(
            "10px", r"10\pdfpxdimen"
        )


@pytest.mark.parametrize("main", [None, "main.tex"])
async def test_native_compile_preserves_package_internal_commands(tmp_path, main):
    if not find_compiler("tectonic"):
        pytest.skip("Optional native Tectonic not installed")
    root = tmp_path / "source"
    root.mkdir()
    (root / "diagnostic.sty").write_text(PACKAGE, encoding="utf-8")
    (root / "main.tex").write_text(
        r"\documentclass{article}\usepackage{diagnostic}\begin{document}"
        r"\diagnosticheading\diagnosticrule\end{document}",
        encoding="utf-8",
    )
    prepare_engine_sources(root, "tectonic", main=main)

    async def notify(_):
        pass

    pdf, warnings = await compile_pdf(
        root, "main.tex", tmp_path / "build", "tectonic", notify
    )
    assert not warnings
    assert "Package heading retained." in PdfReader(pdf).pages[0].extract_text()
