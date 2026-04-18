import argparse
import json
import math
import os
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

try:
    from rich.progress import (
        Progress,
        BarColumn,
        TextColumn,
        TimeElapsedColumn,
        TimeRemainingColumn,
        MofNCompleteColumn,
    )
    HAS_RICH = True
except ImportError:
    HAS_RICH = False


MAX_RESULTS_PER_PAGE = 20


def out(text: str = "") -> None:
    print(text, flush=True)


def shorten_filename(name: str, max_len: int = 50) -> str:
    if len(name) <= max_len:
        return name
    return name[: max_len - 3] + "..."


def find_opf_path(zf: zipfile.ZipFile) -> str | None:
    try:
        container_xml = zf.read("META-INF/container.xml")
    except KeyError:
        return None

    root = ET.fromstring(container_xml)
    ns = {"c": "urn:oasis:names:tc:opendocument:xmlns:container"}

    rootfile = root.find(".//c:rootfile", ns)
    if rootfile is None:
        return None

    return rootfile.attrib.get("full-path")


def extract_metadata(epub_path: Path) -> tuple[str, str]:
    title = epub_path.stem
    author = "(sem autor)"

    try:
        with zipfile.ZipFile(epub_path, "r") as zf:
            opf_path = find_opf_path(zf)
            if not opf_path:
                return title, author

            opf_data = zf.read(opf_path)
            root = ET.fromstring(opf_data)

            ns = {
                "dc": "http://purl.org/dc/elements/1.1/",
            }

            title_el = root.find(".//dc:title", ns)
            creator_el = root.find(".//dc:creator", ns)

            if title_el is not None and title_el.text:
                title = title_el.text.strip()

            if creator_el is not None and creator_el.text:
                author = creator_el.text.strip()

    except Exception:
        pass

    return title, author


def build_index(root: Path) -> list[dict]:
    epub_files = sorted(
        p for p in root.rglob("*")
        if p.is_file() and p.suffix.lower() == ".epub"
    )

    total = len(epub_files)
    items = []

    out(f"[INFO] EPUBs encontrados na biblioteca: {total}")

    if total == 0:
        return items

    rich_enabled = HAS_RICH and sys.stdout.isatty() and os.environ.get("BOOK_PIPELINE_RICH_PROGRESS", "1") != "0"

    if rich_enabled:
        with Progress(
            TextColumn("[cyan]Indexando EPUBs"),
            BarColumn(),
            MofNCompleteColumn(),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
            TimeElapsedColumn(),
            TimeRemainingColumn(),
            TextColumn(""),
            TextColumn("{task.fields[current_file]}"),
            transient=False,
        ) as progress:
            task_id = progress.add_task(
                "index",
                total=total,
                current_file=""
            )

            for epub_file in epub_files:
                progress.update(
                    task_id,
                    current_file=f"[dim]{shorten_filename(epub_file.name)}[/dim]"
                )

                title, author = extract_metadata(epub_file)
                items.append(
                    {
                        "title": title,
                        "author": author,
                        "path": str(epub_file.resolve()),
                        "filename": epub_file.name,
                    }
                )

                progress.advance(task_id)

        out(f"[OK] {len(items)} EPUB(s) indexado(s).")
    else:
        out("[INFO] Usando progresso textual simples.")
        for idx, epub_file in enumerate(epub_files, start=1):
            title, author = extract_metadata(epub_file)
            items.append(
                {
                    "title": title,
                    "author": author,
                    "path": str(epub_file.resolve()),
                    "filename": epub_file.name,
                }
            )

            if idx == 1 or idx % 50 == 0 or idx == total:
                out(f"[INFO] Indexados: {idx}/{total} | {epub_file.name}")

        out(f"[OK] {len(items)} EPUB(s) indexado(s).")

    return items


def normalize(text: str) -> str:
    return text.casefold().strip()


def search_items(items: list[dict], term: str) -> list[dict]:
    term_norm = normalize(term)

    if not term_norm:
        return []

    matches = []
    for item in items:
        haystack = " | ".join(
            [
                item["title"],
                item["author"],
                item["filename"],
                item["path"],
            ]
        ).casefold()

        if term_norm in haystack:
            matches.append(item)

    return matches


def print_page(results: list[dict], page: int, page_size: int) -> None:
    total = len(results)
    total_pages = max(1, math.ceil(total / page_size))
    page = max(1, min(page, total_pages))

    start = (page - 1) * page_size
    end = start + page_size
    chunk = results[start:end]

    out("")
    out(f"Resultados {start + 1}-{min(end, total)} de {total} | página {page}/{total_pages}")
    out("")

    for idx, item in enumerate(chunk, start=start + 1):
        out(f"{idx:03d}. {item['title']}")
        out(f"     Autor: {item['author']}")
        out(f"     Arquivo: {item['filename']}")
        out("")


def interactive_select(results: list[dict], page_size: int) -> dict | None:
    if not results:
        return None

    total_pages = max(1, math.ceil(len(results) / page_size))
    current_page = 1

    while True:
        print_page(results, current_page, page_size)

        out("Comandos: número = selecionar | n = próxima | p = anterior | b = nova busca | q = sair")
        choice = input("> ").strip()

        if not choice:
            continue

        choice_lower = choice.casefold()

        if choice_lower == "n":
            if current_page < total_pages:
                current_page += 1
            else:
                out("Já está na última página.")
            continue

        if choice_lower == "p":
            if current_page > 1:
                current_page -= 1
            else:
                out("Já está na primeira página.")
            continue

        if choice_lower == "b":
            return None

        if choice_lower == "q":
            raise SystemExit(0)

        if choice.isdigit():
            index = int(choice)
            if 1 <= index <= len(results):
                return results[index - 1]

            out("Número fora da faixa.")
            continue

        out("Comando inválido.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True, help="Pasta raiz da biblioteca EPUB")
    parser.add_argument("--selection-output", required=True, help="Arquivo JSON para gravar a seleção")
    args = parser.parse_args()

    root = Path(args.root)
    selection_output = Path(args.selection_output)

    if not root.exists():
        out(f"[ERRO] Pasta nao encontrada: {root}")
        raise SystemExit(1)

    out("")
    out("[INFO] Indexando arquivos EPUB...")
    items = build_index(root)

    if not items:
        out("[WARN] Nenhum arquivo .epub encontrado.")
        raise SystemExit(0)

    while True:
        out("")
        term = input("Digite um termo para buscar por título, autor ou arquivo (ou 'q' para sair): ").strip()

        if not term:
            out("Busca vazia. Digite algo.")
            continue

        if term.casefold() == "q":
            raise SystemExit(0)

        results = search_items(items, term)

        if not results:
            out("[WARN] Nenhum resultado encontrado.")
            continue

        if len(results) > 200:
            out(f"[WARN] Busca ampla demais: {len(results)} resultados.")
            out("Refine o termo para facilitar a seleção.")
            continue

        selected = interactive_select(results, MAX_RESULTS_PER_PAGE)

        if selected is None:
            continue

        selection_output.write_text(
            json.dumps(selected, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )

        out("")
        out("[OK] Livro selecionado.")
        out(f"[OK] Seleção gravada em: {selection_output}")
        return


if __name__ == "__main__":
    main()