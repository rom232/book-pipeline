import argparse
import shutil
import subprocess
from pathlib import Path


def out(text: str = "") -> None:
    print(text, flush=True)


def ensure_input_file(input_path: Path) -> None:
    if not input_path.exists():
        raise FileNotFoundError(f"Arquivo de entrada não encontrado: {input_path}")

    if not input_path.is_file():
        raise FileNotFoundError(f"O caminho de entrada não é um arquivo: {input_path}")


def ensure_converter() -> str:
    converter_path = shutil.which("ebook-convert")

    if not converter_path:
        raise FileNotFoundError(
            "A ferramenta 'ebook-convert' não foi encontrada no PATH. "
            "Instale o Calibre e garanta que o comando esteja disponível."
        )

    return converter_path


def ensure_output_directory(output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)


def run_conversion(converter: str, input_path: Path, output_path: Path) -> None:
    command = [
        converter,
        str(input_path),
        str(output_path),
    ]

    out("[INFO] Iniciando conversão...")
    out(f"[INFO] Entrada: {input_path}")
    out(f"[INFO] Saída: {output_path}")
    out("")

    result = subprocess.run(
        command,
        text=True,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )

    if result.stdout:
        out(result.stdout.strip())

    if result.returncode != 0:
        if result.stderr:
            out(result.stderr.strip())
        raise RuntimeError(
            f"Falha na conversão do EPUB. Código de saída: {result.returncode}"
        )

    out("")
    out("[OK] Conversão concluída com sucesso.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Converte um arquivo EPUB usando ebook-convert."
    )
    parser.add_argument(
        "--input",
        required=True,
        help="Caminho do arquivo EPUB de entrada.",
    )
    parser.add_argument(
        "--output",
        required=True,
        help="Caminho do arquivo de saída (ex.: book.html ou book.txt).",
    )

    args = parser.parse_args()

    input_path = Path(args.input).resolve()
    output_path = Path(args.output).resolve()

    try:
        ensure_input_file(input_path)
        converter = ensure_converter()
        ensure_output_directory(output_path)
        run_conversion(converter, input_path, output_path)
    except Exception as exc:
        out(f"[ERRO] {exc}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()