import shutil
from pathlib import Path
from urllib.parse import unquote

STORAGE_ROOT = Path("storage")

MEDIA_FOLDERS = {
    "image": "Images",
    "audio": "Audio",
    "video": "Video",
    "html": "Html",
}


def ensure_storage_root() -> Path:
    STORAGE_ROOT.mkdir(parents=True, exist_ok=True)
    return STORAGE_ROOT


def package_dir(package_id: int) -> Path:
    return STORAGE_ROOT / str(package_id)


def create_package_dir(package_id: int) -> Path:
    path = package_dir(package_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def remove_package_dir(package_id: int) -> None:
    shutil.rmtree(package_dir(package_id), ignore_errors=True)


def normalize_media_path(rel_path: str) -> str:
    return "/".join(
        unquote(part) for part in rel_path.replace("\\", "/").split("/") if part
    )


def resolve_package_file(package_id: int, file_path: str) -> Path | None:
    pkg_dir = package_dir(package_id).resolve()
    normalized = normalize_media_path(file_path)
    target = pkg_dir.joinpath(*normalized.split("/")).resolve()
    if str(target).startswith(str(pkg_dir)) and target.is_file():
        return target
    return None


def save_media_file(
    package_id: int, media_type: str, filename: str, content: bytes
) -> str:
    folder = MEDIA_FOLDERS.get(media_type)
    if not folder:
        raise ValueError(f"Unknown media type: {media_type}")

    dest_dir = package_dir(package_id) / folder
    dest_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(filename).name
    (dest_dir / safe_name).write_bytes(content)
    return f"{folder}/{safe_name}"


def remove_media_file(package_id: int, media_ref: str | None) -> None:
    if not media_ref:
        return
    path = resolve_package_file(package_id, media_ref)
    if path is not None:
        path.unlink()


def save_imported_media_files(
    package_id: int, media_files: dict[str, bytes]
) -> None:
    pkg_dir = create_package_dir(package_id)
    for rel_path, content in media_files.items():
        normalized = normalize_media_path(rel_path)
        dest = pkg_dir.joinpath(*normalized.split("/"))
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(content)
