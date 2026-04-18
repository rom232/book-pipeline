import argparse
import json
import re
import shutil
from pathlib import Path


DEFAULT_MAX_CHARS = 4000
DEFAULT_OVERLAP_CHARS = 400


def out(text: str = "") -> None:
    print(text, flush=True)


def ensure_input_dir(path: Path) -> None:
    if not path.exists():
        raise FileNotFoundError(f"Pasta de entrada não encontrada: {path}")
    if not path.is_dir():
        raise NotADirectoryError(f"O caminho de entrada não é uma pasta: {path}")


def ensure_output_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def clean_output_dir(path: Path) -> None:
    if not path.exists():
        path.mkdir(parents=True, exist_ok=True)
        return

    for item in path.iterdir():
        if item.is_file():
            item.unlink()
        elif item.is_dir():
            shutil.rmtree(item)


def normalize_line_endings(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def collapse_inline_spaces(text: str) -> str:
    lines = [re.sub(r"[ \t]+", " ", line) for line in text.split("\n")]
    return "\n".join(lines)


def collapse_blank_lines(text: str, max_blank_lines: int = 1) -> str:
    max_seq = max_blank_lines + 1
    pattern = r"\n{" + str(max_seq + 1) + r",}"
    replacement = "\n" * max_seq
    return re.sub(pattern, replacement, text)


def normalize_body_text(text: str) -> str:
    text = normalize_line_endings(text)
    text = collapse_inline_spaces(text)
    text = collapse_blank_lines(text, max_blank_lines=1)
    return text.strip()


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


def parse_metadata_from_header(header_lines: list[str]) -> dict:
    metadata = {
        "section_type": "unknown",
        "bucket": "other",
        "spine_position": None,
        "source_path": None,
    }

    for line in header_lines:
        raw = line.lstrip("#").strip()
        if ":" not in raw:
            continue

        key, value = raw.split(":", 1)
        key = key.strip().lower()
        value = value.strip()

        if key == "section_type":
            metadata["section_type"] = value.lower()
        elif key == "bucket":
            metadata["bucket"] = value.lower()
        elif key == "spine_position":
            try:
                metadata["spine_position"] = int(value)
            except ValueError:
                metadata["spine_position"] = None
        elif key == "source_path":
            metadata["source_path"] = value

    return metadata


def normalize_paragraphs(body: str) -> list[str]:
    body = normalize_body_text(body)
    if not body:
        return []

    paragraphs = []
    for part in re.split(r"\n{2,}", body):
        cleaned = part.strip()
        if cleaned:
            paragraphs.append(cleaned)

    return paragraphs


def find_safe_split_position(text: str, max_chars: int) -> int:
    if len(text) <= max_chars:
        return len(text)

    window = text[:max_chars]

    candidates = [
        window.rfind("\n\n"),
        window.rfind("\n"),
        window.rfind(". "),
        window.rfind("! "),
        window.rfind("? "),
        window.rfind("; "),
        window.rfind(": "),
        window.rfind(", "),
        window.rfind(" "),
    ]

    best = max(candidates)
    if best < int(max_chars * 0.6):
        return max_chars

    return best + 1


def split_large_paragraph(text: str, max_chars: int) -> list[str]:
    parts: list[str] = []
    remaining = text.strip()

    while remaining:
        if len(remaining) <= max_chars:
            parts.append(remaining.strip())
            break

        cut = find_safe_split_position(remaining, max_chars)
        left = remaining[:cut].strip()
        right = remaining[cut:].strip()

        if not left:
            left = remaining[:max_chars].strip()
            right = remaining[max_chars:].strip()

        parts.append(left)
        remaining = right

    return [part for part in parts if part]


def expand_paragraphs(paragraphs: list[str], max_chars: int) -> list[str]:
    expanded: list[str] = []

    for paragraph in paragraphs:
        if len(paragraph) <= max_chars:
            expanded.append(paragraph)
        else:
            expanded.extend(split_large_paragraph(paragraph, max_chars))

    return expanded


def build_base_chunks(paragraphs: list[str], max_chars: int) -> list[str]:
    if not paragraphs:
        return []

    chunks: list[str] = []
    current_parts: list[str] = []
    current_len = 0

    for paragraph in paragraphs:
        addition_len = len(paragraph) if not current_parts else len(paragraph) + 2

        if current_parts and (current_len + addition_len) > max_chars:
            chunks.append("\n\n".join(current_parts).strip())
            current_parts = [paragraph]
            current_len = len(paragraph)
            continue

        current_parts.append(paragraph)
        current_len += addition_len

    if current_parts:
        chunks.append("\n\n".join(current_parts).strip())

    return [chunk for chunk in chunks if chunk.strip()]


def build_overlap_prefix(previous_chunk: str, overlap_chars: int) -> str:
    if overlap_chars <= 0 or not previous_chunk.strip():
        return ""

    tail = previous_chunk[-overlap_chars:].strip()
    if not tail:
        return ""

    if len(tail) <= overlap_chars:
        return tail

    first_space = tail.find(" ")
    if first_space != -1 and first_space < len(tail) - 1:
        tail = tail[first_space + 1:].strip()

    return tail


def apply_overlap(chunks: list[str], overlap_chars: int, max_chars: int) -> list[str]:
    if not chunks:
        return []

    if overlap_chars <= 0:
        return chunks

    overlapped = [chunks[0]]

    for i in range(1, len(chunks)):
        prefix = build_overlap_prefix(chunks[i - 1], overlap_chars)
        current = chunks[i].strip()

        if prefix:
            merged = f"{prefix}\n\n{current}".strip()
        else:
            merged = current

        if len(merged) > max_chars:
            excess = len(merged) - max_chars
            merged = merged[excess:].strip()

            first_break = merged.find("\n\n")
            if 0 <= first_break < len(merged) - 2:
                merged = merged[first_break + 2:].strip()

            if not merged:
                merged = current[-max_chars:].strip()

        overlapped.append(merged)

    return overlapped


def build_chunks(body: str, max_chars: int, overlap_chars: int) -> list[dict]:
    paragraphs = normalize_paragraphs(body)
    paragraphs = expand_paragraphs(paragraphs, max_chars)
    base_chunks = build_base_chunks(paragraphs, max_chars)
    final_chunks = apply_overlap(base_chunks, overlap_chars, max_chars)

    chunks: list[dict] = []
    search_start = 0

    for idx, chunk_text in enumerate(final_chunks, start=1):
        normalized_chunk = chunk_text.strip()

        found_at = body.find(normalized_chunk, search_start)
        if found_at == -1:
            found_at = body.find(normalized_chunk)

        if found_at == -1:
            char_start = None
            char_end = None
        else:
            char_start = found_at
            char_end = found_at + len(normalized_chunk)
            search_start = max(found_at, search_start)

        chunks.append(
            {
                "chunk_index": idx,
                "text": normalized_chunk,
                "char_start": char_start,
                "char_end": char_end,
            }
        )

    total = len(chunks)
    for item in chunks:
        item["chunk_total"] = total

    return chunks


def sanitize_stem(filename: str) -> str:
    stem = Path(filename).stem
    stem = re.sub(r"[^\w\-]+", "-", stem, flags=re.UNICODE)
    stem = re.sub(r"-{2,}", "-", stem).strip("-")
    return stem or "chunk"


def build_chunk_filename(global_index: int, chunk_index: int, source_filename: str) -> str:
    source_stem = sanitize_stem(source_filename)
    return f"{global_index:03d}-{chunk_index:02d}-{source_stem}.chunk.txt"


def build_chunk_header(
    source_file: str,
    metadata: dict,
    chunk_index: int,
    chunk_total: int,
    char_start,
    char_end,
) -> list[str]:
    lines = [
        f"# source_file: {source_file}",
        f"# section_type: {metadata.get('section_type', 'unknown')}",
        f"# bucket: {metadata.get('bucket', 'other')}",
        f"# spine_position: {metadata.get('spine_position')}",
        f"# source_path: {metadata.get('source_path')}",
        f"# chunk_index: {chunk_index}",
        f"# chunk_total: {chunk_total}",
        f"# char_start: {char_start}",
        f"# char_end: {char_end}",
    ]
    return lines


def write_chunk_file(
    output_path: Path,
    header_lines: list[str],
    chunk_text: str,
) -> None:
    payload: list[str] = []
    payload.extend(header_lines)
    payload.append("")
    payload.append(chunk_text.strip())
    payload.append("")

    output_path.write_text("\n".join(payload), encoding="utf-8")


def process_corpus_file(
    input_file: Path,
    output_dir: Path,
    global_counter_start: int,
    max_chars: int,
    overlap_chars: int,
) -> tuple[list[dict], int]:
    raw = input_file.read_text(encoding="utf-8", errors="replace")
    header_lines, body = split_header_and_body(raw)
    metadata = parse_metadata_from_header(header_lines)

    normalized_body = normalize_body_text(body)
    if not normalized_body:
        return [], global_counter_start

    chunks = build_chunks(
        body=normalized_body,
        max_chars=max_chars,
        overlap_chars=overlap_chars,
    )

    manifest_items: list[dict] = []
    global_counter = global_counter_start

    for chunk in chunks:
        chunk_file = build_chunk_filename(
            global_index=global_counter,
            chunk_index=chunk["chunk_index"],
            source_filename=input_file.name,
        )
        output_path = output_dir / chunk_file

        chunk_header = build_chunk_header(
            source_file=input_file.name,
            metadata=metadata,
            chunk_index=chunk["chunk_index"],
            chunk_total=chunk["chunk_total"],
            char_start=chunk["char_start"],
            char_end=chunk["char_end"],
        )

        write_chunk_file(
            output_path=output_path,
            header_lines=chunk_header,
            chunk_text=chunk["text"],
        )

        manifest_items.append(
            {
                "chunk_file": chunk_file,
                "source_file": input_file.name,
                "section_type": metadata.get("section_type", "unknown"),
                "bucket": metadata.get("bucket", "other"),
                "spine_position": metadata.get("spine_position"),
                "source_path": metadata.get("source_path"),
                "chunk_index": chunk["chunk_index"],
                "chunk_total": chunk["chunk_total"],
                "char_start": chunk["char_start"],
                "char_end": chunk["char_end"],
                "chars": len(chunk["text"]),
            }
        )

        global_counter += 1

    return manifest_items, global_counter


def write_manifest(manifest: list[dict], output_path: Path) -> None:
    output_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def summarize_manifest(manifest: list[dict], max_chars: int, overlap_chars: int) -> dict:
    total_chunks = len(manifest)
    total_sources = len({item["source_file"] for item in manifest})

    by_type: dict[str, int] = {}
    for item in manifest:
        section_type = item.get("section_type", "unknown")
        by_type[section_type] = by_type.get(section_type, 0) + 1

    return {
        "total_source_files": total_sources,
        "total_chunks": total_chunks,
        "max_chars": max_chars,
        "overlap_chars": overlap_chars,
        "by_section_type": by_type,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Gera chunks a partir do corpus selecionado."
    )
    parser.add_argument("--input-dir", required=True, help="Pasta corpus de entrada")
    parser.add_argument("--output-dir", required=True, help="Pasta chunks de saída")
    parser.add_argument(
        "--max-chars",
        type=int,
        default=DEFAULT_MAX_CHARS,
        help=f"Tamanho alvo máximo de caracteres por chunk (default: {DEFAULT_MAX_CHARS})",
    )
    parser.add_argument(
        "--overlap-chars",
        type=int,
        default=DEFAULT_OVERLAP_CHARS,
        help=f"Quantidade aproximada de overlap entre chunks (default: {DEFAULT_OVERLAP_CHARS})",
    )
    args = parser.parse_args()

    input_dir = Path(args.input_dir).resolve()
    output_dir = Path(args.output_dir).resolve()

    max_chars = args.max_chars
    overlap_chars = args.overlap_chars

    if max_chars < 500:
        raise SystemExit("[ERRO] --max-chars muito baixo. Use pelo menos 500.")
    if overlap_chars < 0:
        raise SystemExit("[ERRO] --overlap-chars não pode ser negativo.")
    if overlap_chars >= max_chars:
        raise SystemExit("[ERRO] --overlap-chars deve ser menor que --max-chars.")

    manifest_path = output_dir / "chunks_manifest.json"
    summary_path = output_dir / "chunks_summary.json"

    try:
        ensure_input_dir(input_dir)
        ensure_output_dir(output_dir)
        clean_output_dir(output_dir)

        files = sorted(input_dir.glob("*.txt"))
        if not files:
            raise FileNotFoundError(f"Nenhum arquivo .txt encontrado em: {input_dir}")

        out(f"[INFO] Lendo {len(files)} arquivo(s) do corpus...")
        out(f"[INFO] max_chars={max_chars} | overlap_chars={overlap_chars}")

        manifest: list[dict] = []
        global_counter = 1

        for input_file in files:
            file_manifest, global_counter = process_corpus_file(
                input_file=input_file,
                output_dir=output_dir,
                global_counter_start=global_counter,
                max_chars=max_chars,
                overlap_chars=overlap_chars,
            )
            manifest.extend(file_manifest)

        if not manifest:
            raise ValueError("Nenhum chunk foi gerado a partir do corpus.")

        write_manifest(manifest, manifest_path)

        summary = summarize_manifest(
            manifest=manifest,
            max_chars=max_chars,
            overlap_chars=overlap_chars,
        )
        summary_path.write_text(
            json.dumps(summary, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        out(f"[OK] Manifesto salvo em: {manifest_path}")
        out(f"[OK] Resumo salvo em: {summary_path}")
        out(f"[OK] {len(manifest)} chunk(s) gerado(s) em: {output_dir}")

    except Exception as exc:
        out(f"[ERRO] {exc}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()