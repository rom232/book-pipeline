import argparse
import json
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path


DEFAULT_SMALL_CHUNK_THRESHOLD = 800
DEFAULT_LARGE_CHUNK_THRESHOLD = 5000
DEFAULT_OVERLAP_PREVIEW_CHARS = 200


def out(text: str = "") -> None:
    print(text, flush=True)


def ensure_input_dir(path: Path) -> None:
    if not path.exists():
        raise FileNotFoundError(f"Pasta de entrada não encontrada: {path}")
    if not path.is_dir():
        raise NotADirectoryError(f"O caminho de entrada não é uma pasta: {path}")


def normalize_line_endings(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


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
    return header_lines, body.strip()


def parse_header(header_lines: list[str]) -> dict:
    metadata = {}

    for line in header_lines:
        raw = line.lstrip("#").strip()
        if ":" not in raw:
            continue

        key, value = raw.split(":", 1)
        metadata[key.strip().lower()] = value.strip()

    return metadata


def read_chunk_file(path: Path) -> dict:
    raw = path.read_text(encoding="utf-8", errors="replace")
    header_lines, body = split_header_and_body(raw)
    metadata = parse_header(header_lines)

    return {
        "file": path.name,
        "path": str(path.resolve()),
        "header_lines": header_lines,
        "metadata": metadata,
        "body": body,
        "chars": len(body),
        "words": count_words(body),
        "paragraphs": count_paragraphs(body),
    }


def count_words(text: str) -> int:
    if not text.strip():
        return 0
    return len(re.findall(r"\S+", text, flags=re.UNICODE))


def count_paragraphs(text: str) -> int:
    if not text.strip():
        return 0
    return len([p for p in re.split(r"\n{2,}", text) if p.strip()])


def safe_int(value):
    if value is None:
        return None
    try:
        return int(value)
    except Exception:
        return None


def extract_chunk_order(filename: str) -> tuple[int, int]:
    """
    Espera nomes do tipo:
    001-01-chapter-foo.chunk.txt
    """
    m = re.match(r"^(\d+)-(\d+)-", filename)
    if not m:
        return (10**9, 10**9)
    return (int(m.group(1)), int(m.group(2)))


def preview_tail(text: str, chars: int) -> str:
    return text[-chars:].strip() if text.strip() else ""


def preview_head(text: str, chars: int) -> str:
    return text[:chars].strip() if text.strip() else ""


def compute_overlap_signal(previous_text: str, current_text: str, preview_chars: int) -> dict:
    if not previous_text.strip() or not current_text.strip():
        return {
            "tail_preview": "",
            "head_preview": "",
            "same_prefix": False,
            "shared_prefix_chars": 0,
        }

    tail = preview_tail(previous_text, preview_chars)
    head = preview_head(current_text, preview_chars)

    shared = 0
    max_len = min(len(tail), len(head))
    for i in range(max_len):
        if tail[i] != head[i]:
            break
        shared += 1

    return {
        "tail_preview": tail,
        "head_preview": head,
        "same_prefix": shared > 0,
        "shared_prefix_chars": shared,
    }


def inspect_chunks(
    input_dir: Path,
    small_chunk_threshold: int,
    large_chunk_threshold: int,
    overlap_preview_chars: int,
) -> dict:
    files = sorted(input_dir.glob("*.chunk.txt"), key=lambda p: extract_chunk_order(p.name))
    if not files:
        raise FileNotFoundError(f"Nenhum arquivo .chunk.txt encontrado em: {input_dir}")

    chunks = [read_chunk_file(path) for path in files]

    alerts: list[dict] = []
    chars_list = [item["chars"] for item in chunks]
    words_list = [item["words"] for item in chunks]

    by_section_type = Counter()
    by_bucket = Counter()
    by_source_file = Counter()
    source_chunks: dict[str, list[dict]] = defaultdict(list)

    required_keys = {
        "source_file",
        "section_type",
        "bucket",
        "chunk_index",
        "chunk_total",
        "char_start",
        "char_end",
    }

    for chunk in chunks:
        meta = chunk["metadata"]

        source_file = meta.get("source_file", "(missing)")
        section_type = meta.get("section_type", "unknown")
        bucket = meta.get("bucket", "other")

        by_section_type[section_type] += 1
        by_bucket[bucket] += 1
        by_source_file[source_file] += 1
        source_chunks[source_file].append(chunk)

        missing_keys = sorted(k for k in required_keys if k not in meta)
        if missing_keys:
            alerts.append(
                {
                    "type": "missing_metadata",
                    "file": chunk["file"],
                    "missing_keys": missing_keys,
                }
            )

        if chunk["chars"] == 0:
            alerts.append(
                {
                    "type": "empty_body",
                    "file": chunk["file"],
                }
            )

        if 0 < chunk["chars"] < small_chunk_threshold:
            alerts.append(
                {
                    "type": "small_chunk",
                    "file": chunk["file"],
                    "chars": chunk["chars"],
                    "threshold": small_chunk_threshold,
                }
            )

        if chunk["chars"] > large_chunk_threshold:
            alerts.append(
                {
                    "type": "large_chunk",
                    "file": chunk["file"],
                    "chars": chunk["chars"],
                    "threshold": large_chunk_threshold,
                }
            )

        chunk_index = safe_int(meta.get("chunk_index"))
        chunk_total = safe_int(meta.get("chunk_total"))
        if chunk_index is not None and chunk_total is not None:
            if chunk_index < 1 or chunk_total < 1 or chunk_index > chunk_total:
                alerts.append(
                    {
                        "type": "invalid_chunk_index",
                        "file": chunk["file"],
                        "chunk_index": chunk_index,
                        "chunk_total": chunk_total,
                    }
                )

    overlap_findings: list[dict] = []

    for source_file, items in source_chunks.items():
        ordered = sorted(
            items,
            key=lambda item: safe_int(item["metadata"].get("chunk_index")) or 10**9
        )

        declared_total_values = {
            safe_int(item["metadata"].get("chunk_total")) for item in ordered
        }
        declared_total_values.discard(None)

        if len(declared_total_values) > 1:
            alerts.append(
                {
                    "type": "inconsistent_chunk_total",
                    "source_file": source_file,
                    "declared_values": sorted(declared_total_values),
                }
            )

        expected_indexes = []
        real_indexes = []
        for item in ordered:
            idx = safe_int(item["metadata"].get("chunk_index"))
            if idx is not None:
                real_indexes.append(idx)

        if real_indexes:
            expected_indexes = list(range(1, max(real_indexes) + 1))
            if real_indexes != expected_indexes:
                alerts.append(
                    {
                        "type": "non_sequential_chunk_indexes",
                        "source_file": source_file,
                        "indexes_found": real_indexes,
                        "indexes_expected": expected_indexes,
                    }
                )

        for prev_item, curr_item in zip(ordered, ordered[1:]):
            signal = compute_overlap_signal(
                previous_text=prev_item["body"],
                current_text=curr_item["body"],
                preview_chars=overlap_preview_chars,
            )

            if signal["shared_prefix_chars"] >= 80:
                finding = {
                    "source_file": source_file,
                    "previous_chunk": prev_item["file"],
                    "current_chunk": curr_item["file"],
                    "shared_prefix_chars": signal["shared_prefix_chars"],
                    "tail_preview": signal["tail_preview"][:150],
                    "head_preview": signal["head_preview"][:150],
                }
                overlap_findings.append(finding)

    summary = {
        "total_chunks": len(chunks),
        "total_source_files": len(source_chunks),
        "chars": {
            "min": min(chars_list) if chars_list else 0,
            "max": max(chars_list) if chars_list else 0,
            "mean": round(statistics.mean(chars_list), 2) if chars_list else 0,
            "median": round(statistics.median(chars_list), 2) if chars_list else 0,
        },
        "words": {
            "min": min(words_list) if words_list else 0,
            "max": max(words_list) if words_list else 0,
            "mean": round(statistics.mean(words_list), 2) if words_list else 0,
            "median": round(statistics.median(words_list), 2) if words_list else 0,
        },
        "by_section_type": dict(sorted(by_section_type.items())),
        "by_bucket": dict(sorted(by_bucket.items())),
        "by_source_file": dict(sorted(by_source_file.items())),
        "alert_count": len(alerts),
        "overlap_signal_count": len(overlap_findings),
        "thresholds": {
            "small_chunk_threshold": small_chunk_threshold,
            "large_chunk_threshold": large_chunk_threshold,
            "overlap_preview_chars": overlap_preview_chars,
        },
    }

    detailed_chunks = []
    for chunk in chunks:
        meta = chunk["metadata"]
        detailed_chunks.append(
            {
                "file": chunk["file"],
                "source_file": meta.get("source_file"),
                "section_type": meta.get("section_type"),
                "bucket": meta.get("bucket"),
                "chunk_index": safe_int(meta.get("chunk_index")),
                "chunk_total": safe_int(meta.get("chunk_total")),
                "char_start": safe_int(meta.get("char_start")),
                "char_end": safe_int(meta.get("char_end")),
                "chars": chunk["chars"],
                "words": chunk["words"],
                "paragraphs": chunk["paragraphs"],
            }
        )

    return {
        "summary": summary,
        "alerts": alerts,
        "overlap_findings": overlap_findings,
        "chunks": detailed_chunks,
    }


def build_text_summary(report: dict) -> str:
    summary = report["summary"]
    lines: list[str] = []

    lines.append("=== INSPEÇÃO DE CHUNKS ===")
    lines.append("")
    lines.append(f"Total de chunks: {summary['total_chunks']}")
    lines.append(f"Arquivos de origem: {summary['total_source_files']}")
    lines.append("")

    lines.append("Tamanho em caracteres:")
    lines.append(f"  mínimo : {summary['chars']['min']}")
    lines.append(f"  máximo : {summary['chars']['max']}")
    lines.append(f"  média  : {summary['chars']['mean']}")
    lines.append(f"  mediana: {summary['chars']['median']}")
    lines.append("")

    lines.append("Tamanho em palavras:")
    lines.append(f"  mínimo : {summary['words']['min']}")
    lines.append(f"  máximo : {summary['words']['max']}")
    lines.append(f"  média  : {summary['words']['mean']}")
    lines.append(f"  mediana: {summary['words']['median']}")
    lines.append("")

    lines.append("Por section_type:")
    for key, value in summary["by_section_type"].items():
        lines.append(f"  {key}: {value}")
    lines.append("")

    lines.append("Por bucket:")
    for key, value in summary["by_bucket"].items():
        lines.append(f"  {key}: {value}")
    lines.append("")

    lines.append("Chunks por arquivo de origem:")
    for key, value in summary["by_source_file"].items():
        lines.append(f"  {key}: {value}")
    lines.append("")

    lines.append(f"Alertas: {summary['alert_count']}")
    lines.append(f"Sinais de overlap relevante: {summary['overlap_signal_count']}")
    lines.append("")

    if report["alerts"]:
        lines.append("Alertas encontrados:")
        for item in report["alerts"][:50]:
            lines.append(f"  - {json.dumps(item, ensure_ascii=False)}")
        if len(report["alerts"]) > 50:
            lines.append(f"  ... e mais {len(report['alerts']) - 50} alerta(s)")
        lines.append("")
    else:
        lines.append("Nenhum alerta encontrado.")
        lines.append("")

    if report["overlap_findings"]:
        lines.append("Exemplos de overlap detectado:")
        for item in report["overlap_findings"][:20]:
            lines.append(
                f"  - {item['previous_chunk']} -> {item['current_chunk']} | "
                f"shared_prefix_chars={item['shared_prefix_chars']}"
            )
        if len(report["overlap_findings"]) > 20:
            lines.append(f"  ... e mais {len(report['overlap_findings']) - 20} ocorrência(s)")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Inspeciona a qualidade dos chunks gerados a partir do corpus."
    )
    parser.add_argument("--input-dir", required=True, help="Pasta chunks de entrada")
    parser.add_argument(
        "--small-chunk-threshold",
        type=int,
        default=DEFAULT_SMALL_CHUNK_THRESHOLD,
        help=f"Limite para chunk pequeno (default: {DEFAULT_SMALL_CHUNK_THRESHOLD})",
    )
    parser.add_argument(
        "--large-chunk-threshold",
        type=int,
        default=DEFAULT_LARGE_CHUNK_THRESHOLD,
        help=f"Limite para chunk grande (default: {DEFAULT_LARGE_CHUNK_THRESHOLD})",
    )
    parser.add_argument(
        "--overlap-preview-chars",
        type=int,
        default=DEFAULT_OVERLAP_PREVIEW_CHARS,
        help=f"Janela para inspecionar overlap textual (default: {DEFAULT_OVERLAP_PREVIEW_CHARS})",
    )
    args = parser.parse_args()

    input_dir = Path(args.input_dir).resolve()
    json_output = input_dir / "chunks_inspection.json"
    text_output = input_dir / "chunks_inspection_summary.txt"

    try:
        ensure_input_dir(input_dir)

        report = inspect_chunks(
            input_dir=input_dir,
            small_chunk_threshold=args.small_chunk_threshold,
            large_chunk_threshold=args.large_chunk_threshold,
            overlap_preview_chars=args.overlap_preview_chars,
        )

        json_output.write_text(
            json.dumps(report, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        text_output.write_text(
            build_text_summary(report),
            encoding="utf-8",
        )

        out(f"[OK] Relatório JSON salvo em: {json_output}")
        out(f"[OK] Resumo TXT salvo em: {text_output}")
        out(
            f"[OK] chunks={report['summary']['total_chunks']} | "
            f"alertas={report['summary']['alert_count']} | "
            f"overlap_sinais={report['summary']['overlap_signal_count']}"
        )

    except Exception as exc:
        out(f"[ERRO] {exc}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()