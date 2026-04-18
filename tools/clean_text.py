import argparse
import re
from pathlib import Path


def out(text: str = "") -> None:
    print(text, flush=True)


def ensure_input_file(input_path: Path) -> None:
    if not input_path.exists():
        raise FileNotFoundError(f"Arquivo de entrada não encontrado: {input_path}")

    if not input_path.is_file():
        raise FileNotFoundError(f"O caminho de entrada não é um arquivo: {input_path}")


def ensure_output_directory(output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)


def normalize_line_endings(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def fix_hyphenation(text: str) -> str:
    return re.sub(r"(\w)-\n(\w)", r"\1\2", text)


def strip_line_edges(text: str) -> str:
    lines = [line.strip() for line in text.split("\n")]
    return "\n".join(lines)


def collapse_inline_spaces(text: str) -> str:
    lines = [re.sub(r"[ \t]+", " ", line) for line in text.split("\n")]
    return "\n".join(lines)


def collapse_blank_lines(text: str, max_blank_lines: int = 1) -> str:
    max_seq = max_blank_lines + 1
    pattern = r"\n{" + str(max_seq + 1) + r",}"
    replacement = "\n" * max_seq
    return re.sub(pattern, replacement, text)


def clean_text(text: str) -> str:
    text = normalize_line_endings(text)
    text = fix_hyphenation(text)
    text = collapse_inline_spaces(text)
    text = strip_line_edges(text)
    text = collapse_blank_lines(text, max_blank_lines=1)
    text = text.strip() + "\n"
    return text


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Limpa texto convertido de EPUB para preparação do pipeline."
    )
    parser.add_argument(
        "--input",
        required=True,
        help="Caminho do arquivo TXT de entrada.",
    )
    parser.add_argument(
        "--output",
        required=True,
        help="Caminho do arquivo TXT limpo de saída.",
    )
    args = parser.parse_args()

    input_path = Path(args.input).resolve()
    output_path = Path(args.output).resolve()

    try:
        ensure_input_file(input_path)
        ensure_output_directory(output_path)

        raw_text = input_path.read_text(encoding="utf-8", errors="replace")
        cleaned = clean_text(raw_text)
        output_path.write_text(cleaned, encoding="utf-8")
    except Exception as exc:
        out(f"[ERRO] {exc}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()