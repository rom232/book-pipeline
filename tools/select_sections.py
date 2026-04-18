import argparse
import json
import shutil
from pathlib import Path


PROFILES = {
    "core": {
        "include": {"chapter", "body"},
        "exclude": {"cover", "navigation", "toc", "titlepage", "bibliography", "index"},
        "description": "Só núcleo principal.",
    },
    "study": {
        "include": {"chapter", "body", "introduction", "preface"},
        "exclude": {"cover", "navigation", "toc", "titlepage", "bibliography", "index"},
        "description": "Equilíbrio para estudo.",
    },
    "full": {
        "include": {"chapter", "body", "introduction", "preface", "appendix", "postface", "notes"},
        "exclude": {"cover", "navigation", "toc", "titlepage", "bibliography", "index"},
        "description": "Completo útil para estudo.",
    },
    "all": {
        "include": set(),
        "exclude": set(),
        "description": "Inclui absolutamente tudo.",
    },
}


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


def parse_section_header(file_path: Path) -> dict:
    text = file_path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()

    metadata = {
        "section_type": "unknown",
        "bucket": "other",
        "spine_position": None,
        "source_path": None,
    }

    for line in lines:
        if not line.startswith("#"):
            break

        raw = line[1:].strip()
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


def decide_selection(section_type: str, profile: str) -> tuple[bool, str]:
    rules = PROFILES[profile]
    include = rules["include"]
    exclude = rules["exclude"]

    if profile == "all":
        return True, "include_all"

    if section_type in exclude:
        return False, "default_exclude"

    if section_type in include:
        return True, "default_include"

    return False, "unknown_type_excluded"


def build_manifest(input_dir: Path, profile: str) -> list[dict]:
    files = sorted(input_dir.glob("*.txt"))
    manifest = []

    for file_path in files:
        metadata = parse_section_header(file_path)
        section_type = metadata["section_type"]

        selected, reason = decide_selection(section_type, profile)

        manifest.append(
            {
                "file": file_path.name,
                "path": str(file_path.resolve()),
                "section_type": section_type,
                "bucket": metadata["bucket"],
                "spine_position": metadata["spine_position"],
                "source_path": metadata["source_path"],
                "selected": selected,
                "reason": reason,
                "profile": profile,
            }
        )

    return manifest


def write_manifest(manifest: list[dict], manifest_path: Path) -> None:
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def materialize_corpus(manifest: list[dict], input_dir: Path, corpus_dir: Path) -> int:
    clean_output_dir(corpus_dir)

    copied = 0
    for item in manifest:
        if not item["selected"]:
            continue

        src = input_dir / item["file"]
        dst = corpus_dir / item["file"]
        shutil.copy2(src, dst)
        copied += 1

    return copied


def summarize_manifest(manifest: list[dict]) -> dict:
    total = len(manifest)
    selected = sum(1 for item in manifest if item["selected"])

    by_type = {}
    for item in manifest:
        st = item["section_type"]
        by_type.setdefault(st, {"total": 0, "selected": 0})
        by_type[st]["total"] += 1
        if item["selected"]:
            by_type[st]["selected"] += 1

    return {
        "total_sections": total,
        "selected_sections": selected,
        "by_type": by_type,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Seleciona sections úteis para formar o corpus principal."
    )
    parser.add_argument("--input-dir", required=True, help="Pasta sections_clean de entrada")
    parser.add_argument("--selection-dir", required=True, help="Pasta para salvar corpus_selection.json")
    parser.add_argument("--corpus-dir", required=True, help="Pasta de saída do corpus")
    parser.add_argument(
        "--profile",
        default="study",
        choices=sorted(PROFILES.keys()),
        help="Perfil de seleção: core, study, full ou all",
    )
    args = parser.parse_args()

    input_dir = Path(args.input_dir).resolve()
    selection_dir = Path(args.selection_dir).resolve()
    corpus_dir = Path(args.corpus_dir).resolve()
    manifest_path = selection_dir / "corpus_selection.json"
    summary_path = selection_dir / "corpus_selection_summary.json"

    try:
        ensure_input_dir(input_dir)
        ensure_output_dir(selection_dir)
        ensure_output_dir(corpus_dir)

        files = sorted(input_dir.glob("*.txt"))
        if not files:
            raise FileNotFoundError(f"Nenhum arquivo .txt encontrado em: {input_dir}")

        out(f"[INFO] Lendo {len(files)} section(s) com perfil '{args.profile}'...")
        out(f"[INFO] Perfil: {PROFILES[args.profile]['description']}")

        manifest = build_manifest(input_dir, args.profile)
        write_manifest(manifest, manifest_path)

        summary = summarize_manifest(manifest)
        summary_path.write_text(
            json.dumps(summary, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        copied = materialize_corpus(manifest, input_dir, corpus_dir)

        out(f"[OK] Manifesto salvo em: {manifest_path}")
        out(f"[OK] Resumo salvo em: {summary_path}")
        out(f"[OK] {copied} section(s) selecionada(s) para o corpus em: {corpus_dir}")

    except Exception as exc:
        out(f"[ERRO] {exc}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()