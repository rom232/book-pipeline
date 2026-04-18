import argparse
import json
import posixpath
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path


XHTML_NS = {"x": "http://www.w3.org/1999/xhtml"}


def out(text: str = "") -> None:
    print(text, flush=True)


def ensure_input_file(path: Path, label: str) -> None:
    if not path.exists():
        raise FileNotFoundError(f"{label} não encontrado: {path}")
    if not path.is_file():
        raise FileNotFoundError(f"{label} não é um arquivo: {path}")


def ensure_output_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def slugify(text: str, max_len: int = 50) -> str:
    text = text.strip().lower()
    text = re.sub(r"[^\w\s-]", "", text, flags=re.UNICODE)
    text = re.sub(r"[\s_]+", "-", text)
    text = re.sub(r"-{2,}", "-", text).strip("-")
    if not text:
        return "section"
    return text[:max_len].strip("-") or "section"


def normalize_zip_path(path: str) -> str:
    return path.replace("\\", "/")


def extract_text_from_xhtml_bytes(data: bytes) -> str:
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        # fallback bruto, melhor que morrer
        text = data.decode("utf-8", errors="replace")
        text = re.sub(r"<[^>]+>", " ", text)
        text = re.sub(r"[ \t]+", " ", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

    body = root.find(".//x:body", XHTML_NS)
    if body is None:
        body = root

    chunks: list[str] = []

    block_tags = {
        "p", "div", "section", "article", "header", "footer",
        "blockquote", "li", "ul", "ol",
        "h1", "h2", "h3", "h4", "h5", "h6",
        "title"
    }

    def local_name(tag: str) -> str:
        if "}" in tag:
            return tag.split("}", 1)[1].lower()
        return tag.lower()

    def visit(node):
        tag = local_name(node.tag) if isinstance(node.tag, str) else ""

        text_parts = []
        if node.text:
            text_parts.append(node.text)

        for child in list(node):
            visit(child)
            if child.tail:
                text_parts.append(child.tail)

        merged = "".join(text_parts).strip()
        if merged and tag in block_tags:
            chunks.append(merged)

    visit(body)

    text = "\n\n".join(chunks)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def guess_heading_from_text(text: str) -> str | None:
    for line in text.splitlines():
        s = line.strip()
        if s:
            return s[:80]
    return None


def classify_bucket(type_guess: str) -> str:
    tg = (type_guess or "").lower()

    if tg in {"cover", "titlepage", "navigation", "toc", "preface", "introduction"}:
        return "front"
    if tg in {"appendix", "notes", "bibliography", "index", "postface"}:
        return "back"
    if tg in {"chapter", "body"}:
        return "body"
    return "other"


def build_filename(position: int, type_guess: str, heading: str | None, counters: dict[str, int]) -> str:
    tg = (type_guess or "section").lower()
    counters[tg] = counters.get(tg, 0) + 1

    base = tg
    if heading:
        heading_slug = slugify(heading, max_len=35)
        if heading_slug and heading_slug != tg:
            base = f"{tg}-{heading_slug}"

    return f"{position:02d}-{counters[tg]:02d}-{base}.txt"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Extrai seções do EPUB com base na análise estrutural."
    )
    parser.add_argument("--epub", required=True, help="Caminho do book.epub")
    parser.add_argument("--analysis", required=True, help="Caminho do epub_structure.json")
    parser.add_argument("--output-dir", required=True, help="Pasta de saída das seções")
    args = parser.parse_args()

    epub_path = Path(args.epub).resolve()
    analysis_path = Path(args.analysis).resolve()
    output_dir = Path(args.output_dir).resolve()

    try:
        ensure_input_file(epub_path, "EPUB")
        ensure_input_file(analysis_path, "JSON de análise")
        ensure_output_dir(output_dir)

        analysis = json.loads(analysis_path.read_text(encoding="utf-8"))

        spine = analysis.get("spine", [])
        if not spine:
            raise ValueError("JSON de análise sem itens de spine.")

        counters: dict[str, int] = {}
        created = 0

        out("[INFO] Extraindo seções do EPUB...")

        with zipfile.ZipFile(epub_path, "r") as zf:
            for item in spine:
                manifest_item = item.get("manifest_item") or {}
                full_path = manifest_item.get("full_path")
                media_type = manifest_item.get("media_type", "")
                linear = item.get("linear", "yes")
                type_guess = item.get("type_guess", "unknown")
                position = int(item.get("position", 0))

                if not full_path:
                    continue

                full_path = normalize_zip_path(full_path)

                if linear == "no":
                    continue

                if media_type not in ("application/xhtml+xml", "text/html"):
                    continue

                try:
                    raw = zf.read(full_path)
                except KeyError:
                    continue

                text = extract_text_from_xhtml_bytes(raw)
                if not text.strip():
                    continue

                heading = guess_heading_from_text(text)
                filename = build_filename(position, type_guess, heading, counters)
                output_path = output_dir / filename

                bucket = classify_bucket(type_guess)

                payload = []
                payload.append(f"# section_type: {type_guess}")
                payload.append(f"# bucket: {bucket}")
                payload.append(f"# spine_position: {position}")
                payload.append(f"# source_path: {full_path}")
                payload.append("")
                payload.append(text.strip())
                payload.append("")

                output_path.write_text("\n".join(payload), encoding="utf-8")
                created += 1

        if created == 0:
            raise ValueError("Nenhuma seção textual útil foi extraída do EPUB.")

        out(f"[OK] {created} seção(ões) extraída(s) em: {output_dir}")

    except Exception as exc:
        out(f"[ERRO] {exc}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()