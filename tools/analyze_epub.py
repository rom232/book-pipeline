import argparse
import json
import posixpath
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path


def out(text: str = "") -> None:
    print(text, flush=True)


def ensure_input_file(input_path: Path) -> None:
    if not input_path.exists():
        raise FileNotFoundError(f"Arquivo de entrada não encontrado: {input_path}")

    if not input_path.is_file():
        raise FileNotFoundError(f"O caminho de entrada não é um arquivo: {input_path}")


def ensure_output_file_parent(output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)


def normalize_zip_path(path: str) -> str:
    return path.replace("\\", "/")


def zip_join(base_file: str, relative_path: str) -> str:
    base_dir = posixpath.dirname(base_file)
    joined = posixpath.normpath(posixpath.join(base_dir, relative_path))
    return normalize_zip_path(joined)


def read_xml_from_zip(zf: zipfile.ZipFile, path: str):
    data = zf.read(path)
    return ET.fromstring(data)


def find_container_rootfile(zf: zipfile.ZipFile) -> str:
    root = read_xml_from_zip(zf, "META-INF/container.xml")
    ns = {"c": "urn:oasis:names:tc:opendocument:xmlns:container"}

    rootfile = root.find(".//c:rootfile", ns)
    if rootfile is None:
        raise ValueError("container.xml não contém rootfile.")

    full_path = rootfile.attrib.get("full-path")
    if not full_path:
        raise ValueError("rootfile sem atributo full-path.")

    return normalize_zip_path(full_path)


def parse_metadata(opf_root):
    ns = {
        "dc": "http://purl.org/dc/elements/1.1/",
    }

    def text_or_none(xpath: str):
        el = opf_root.find(xpath, ns)
        if el is not None and el.text:
            return el.text.strip()
        return None

    creators = []
    for creator in opf_root.findall(".//dc:creator", ns):
        if creator.text and creator.text.strip():
            creators.append(creator.text.strip())

    subjects = []
    for subject in opf_root.findall(".//dc:subject", ns):
        if subject.text and subject.text.strip():
            subjects.append(subject.text.strip())

    metadata = {
        "title": text_or_none(".//dc:title"),
        "creators": creators,
        "language": text_or_none(".//dc:language"),
        "identifier": text_or_none(".//dc:identifier"),
        "publisher": text_or_none(".//dc:publisher"),
        "date": text_or_none(".//dc:date"),
        "description": text_or_none(".//dc:description"),
        "subjects": subjects,
    }

    return metadata


def parse_manifest_and_spine(opf_root, opf_path: str):
    ns = {
        "opf": "http://www.idpf.org/2007/opf",
    }

    manifest = {}
    for item in opf_root.findall(".//opf:manifest/opf:item", ns):
        item_id = item.attrib.get("id")
        href = item.attrib.get("href")
        media_type = item.attrib.get("media-type")
        properties = item.attrib.get("properties", "")

        if item_id and href:
            full_path = zip_join(opf_path, href)
            manifest[item_id] = {
                "id": item_id,
                "href": href,
                "full_path": full_path,
                "media_type": media_type,
                "properties": properties.split() if properties else [],
            }

    spine = []
    spine_root = opf_root.find(".//opf:spine", ns)
    toc_id = spine_root.attrib.get("toc") if spine_root is not None else None

    if spine_root is not None:
        for itemref in spine_root.findall("opf:itemref", ns):
            idref = itemref.attrib.get("idref")
            linear = itemref.attrib.get("linear", "yes")

            spine.append(
                {
                    "idref": idref,
                    "linear": linear,
                    "manifest_item": manifest.get(idref),
                }
            )

    return manifest, spine, toc_id


def extract_ncx_toc(zf: zipfile.ZipFile, ncx_path: str):
    try:
        root = read_xml_from_zip(zf, ncx_path)
    except Exception:
        return []

    ns = {"ncx": "http://www.daisy.org/z3986/2005/ncx/"}

    entries = []
    for navpoint in root.findall(".//ncx:navPoint", ns):
        label_el = navpoint.find(".//ncx:text", ns)
        content_el = navpoint.find("./ncx:content", ns)

        label = label_el.text.strip() if label_el is not None and label_el.text else None
        src = content_el.attrib.get("src") if content_el is not None else None

        entries.append(
            {
                "label": label,
                "src": src,
            }
        )

    return entries


def extract_nav_landmarks(zf: zipfile.ZipFile, nav_path: str):
    try:
        root = read_xml_from_zip(zf, nav_path)
    except Exception:
        return {"toc": [], "landmarks": []}

    xhtml_ns = {"x": "http://www.w3.org/1999/xhtml"}

    toc_entries = []
    landmarks = []

    for nav in root.findall(".//x:nav", xhtml_ns):
        epub_type = nav.attrib.get("{http://www.idpf.org/2007/ops}type", "")
        nav_type = nav.attrib.get("type", "")

        current_kind = epub_type or nav_type

        for a in nav.findall(".//x:a", xhtml_ns):
            href = a.attrib.get("href")
            text = "".join(a.itertext()).strip()

            entry = {
                "label": text or None,
                "href": href,
            }

            if "landmarks" in current_kind:
                landmarks.append(entry)
            else:
                toc_entries.append(entry)

    return {"toc": toc_entries, "landmarks": landmarks}


def classify_spine_item(item):
    manifest_item = item.get("manifest_item")
    if not manifest_item:
        return "unknown"

    full_path = manifest_item.get("full_path", "").lower()
    props = set(manifest_item.get("properties", []))
    media_type = manifest_item.get("media_type", "")

    if "cover-image" in props:
        return "cover"

    if "nav" in props:
        return "navigation"

    if media_type not in ("application/xhtml+xml", "text/html"):
        return "resource"

    filename = Path(full_path).name.lower()

    keywords = {
        "cover": ["cover"],
        "titlepage": ["title", "titlepage"],
        "toc": ["toc", "contents", "sumario", "sumário"],
        "preface": ["preface", "prefacio", "prefácio"],
        "introduction": ["introduction", "introducao", "introdução", "intro"],
        "chapter": ["chapter", "capitulo", "capítulo", "ch0", "ch1", "ch2", "ch3"],
        "appendix": ["appendix", "apendice", "apêndice"],
        "notes": ["notes", "notas"],
        "bibliography": ["bibliography", "references", "referencias", "referências"],
        "index": ["index", "indice", "índice"],
        "postface": ["postface", "posfacio", "posfácio", "afterword"],
    }

    for kind, words in keywords.items():
        if any(word in filename for word in words):
            return kind

    return "body"


def analyze_epub(epub_path: Path):
    with zipfile.ZipFile(epub_path, "r") as zf:
        opf_path = find_container_rootfile(zf)
        opf_root = read_xml_from_zip(zf, opf_path)

        metadata = parse_metadata(opf_root)
        manifest, spine, toc_id = parse_manifest_and_spine(opf_root, opf_path)

        ncx_entries = []
        nav_entries = {"toc": [], "landmarks": []}

        if toc_id and toc_id in manifest:
            ncx_path = manifest[toc_id]["full_path"]
            ncx_entries = extract_ncx_toc(zf, ncx_path)

        nav_item = None
        for item in manifest.values():
            if "nav" in item.get("properties", []):
                nav_item = item
                break

        if nav_item:
            nav_entries = extract_nav_landmarks(zf, nav_item["full_path"])

        spine_analysis = []
        for position, item in enumerate(spine, start=1):
            classified = classify_spine_item(item)
            spine_analysis.append(
                {
                    "position": position,
                    "idref": item.get("idref"),
                    "linear": item.get("linear"),
                    "type_guess": classified,
                    "manifest_item": item.get("manifest_item"),
                }
            )

        return {
            "epub_path": str(epub_path),
            "opf_path": opf_path,
            "metadata": metadata,
            "manifest_count": len(manifest),
            "spine_count": len(spine),
            "toc_id": toc_id,
            "toc_ncx": ncx_entries,
            "nav": nav_entries,
            "spine": spine_analysis,
        }


def main():
    parser = argparse.ArgumentParser(
        description="Analisa a estrutura interna de um EPUB sem alterar o fluxo atual."
    )
    parser.add_argument("--input", required=True, help="Arquivo EPUB de entrada")
    parser.add_argument("--output", required=True, help="Arquivo JSON de saída")
    args = parser.parse_args()

    input_path = Path(args.input).resolve()
    output_path = Path(args.output).resolve()

    try:
        ensure_input_file(input_path)
        ensure_output_file_parent(output_path)

        out("[INFO] Analisando estrutura do EPUB...")
        result = analyze_epub(input_path)

        output_path.write_text(
            json.dumps(result, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        out(f"[OK] Análise salva em: {output_path}")
    except Exception as exc:
        out(f"[ERRO] {exc}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()