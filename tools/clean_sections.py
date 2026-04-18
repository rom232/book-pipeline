import argparse
import re
from pathlib import Path


def out(text: str = "") -> None:
    print(text, flush=True)


def ensure_input_dir(path: Path) -> None:
    if not path.exists():
        raise FileNotFoundError(f"Pasta de entrada não encontrada: {path}")
    if not path.is_dir():
        raise NotADirectoryError(f"O caminho de entrada não é uma pasta: {path}")


def ensure_output_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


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
    text = text.strip()
    return text


def split_header_and_body(text: str) -> tuple[list[str], str]:
    text = normalize_line_endings(text)
    lines = text.split("\n")

    header_lines: list[str] = []
    body_start = 0

    for i, line in enumerate(lines):
        if line.startswith("#"):
            header_lines.append(line.rstrip())
            body_start = i + 1
            continue

        if not line.strip() and header_lines:
            body_start = i + 1
            continue

        break

    body = "\n".join(lines[body_start:])
    return header_lines, body


def merge_header_and_body(header_lines: list[str], body: str) -> str:
    parts: list[str] = []

    if header_lines:
        parts.extend(header_lines)
        parts.append("")

    if body.strip():
        parts.append(body.strip())

    return "\n".join(parts).strip() + "\n"


def process_file(input_file: Path, output_file: Path) -> None:
    raw = input_file.read_text(encoding="utf-8", errors="replace")
    header_lines, body = split_header_and_body(raw)
    cleaned_body = clean_text(body)
    final_text = merge_header_and_body(header_lines, cleaned_body)
    output_file.write_text(final_text, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Limpa arquivos de sections preservando o cabeçalho técnico."
    )
    parser.add_argument("--input-dir", required=True, help="Pasta sections de entrada")
    parser.add_argument("--output-dir", required=True, help="Pasta sections_clean de saída")
    args = parser.parse_args()

    input_dir = Path(args.input_dir).resolve()
    output_dir = Path(args.output_dir).resolve()

    try:
        ensure_input_dir(input_dir)
        ensure_output_dir(output_dir)

        files = sorted(input_dir.glob("*.txt"))
        if not files:
            raise FileNotFoundError(f"Nenhum arquivo .txt encontrado em: {input_dir}")

        out(f"[INFO] Limpando {len(files)} section(s)...")

        processed = 0
        for input_file in files:
            output_file = output_dir / input_file.name
            process_file(input_file, output_file)
            processed += 1

        out(f"[OK] {processed} section(s) limpa(s) em: {output_dir}")

    except Exception as exc:
        out(f"[ERRO] {exc}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()