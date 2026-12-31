#!/usr/bin/env python3
"""把 incoming/ 里的宠物包 zip 自动合并进在线宠物库。

安全规则：
- 只处理 incoming/ 下的 .zip（内含 .petpack）和直接上传的 .petpack；
- 拒绝绝对路径、.. 路径穿越、符号链接、超大文件；
- petpack 内部只允许白名单文件（pet.json / spritesheet / preview / credits）。
"""
import hashlib
import io
import json
import re
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
INCOMING = ROOT / "incoming"
LIB_CANDIDATES = [ROOT / "在线宠物库-GitHub上传包", ROOT]
MAX_ZIP_BYTES = 60 * 1024 * 1024
MAX_PETPACK_BYTES = 14 * 1024 * 1024
MAX_ENTRY_BYTES = 20 * 1024 * 1024
ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
ALLOWED_PET_FILES = {"pet.json", "spritesheet.webp", "spritesheet.png",
                     "preview.webp", "preview.png", "credits.txt"}


def find_library() -> Path:
    for cand in LIB_CANDIDATES:
        if (cand / "catalog.json").is_file():
            return cand
    lib = LIB_CANDIDATES[0]
    lib.mkdir(parents=True, exist_ok=True)
    return lib


def safe_entry_name(name: str) -> str | None:
    """返回规范化相对路径；危险路径返回 None。"""
    if not name or name.endswith("/"):
        return None
    p = PurePosixPath(name.replace("\\", "/"))
    if p.is_absolute() or any(part in ("..", "") for part in p.parts):
        return None
    if p.parts and re.match(r"^[a-zA-Z]:$", p.parts[0]):
        return None
    return str(p)


def is_symlink(info: zipfile.ZipInfo) -> bool:
    return (info.external_attr >> 16) & 0o170000 == 0o120000


def read_zip_entries(data: bytes) -> dict[str, bytes]:
    entries = {}
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        for info in zf.infolist():
            name = safe_entry_name(info.filename)
            if name is None or is_symlink(info):
                continue
            if info.file_size > MAX_ENTRY_BYTES:
                raise ValueError(f"文件过大: {info.filename}")
            entries[name] = zf.read(info)
    return entries


def parse_petpack(data: bytes) -> tuple[dict, bytes | None, str]:
    """校验 petpack，返回 (pet.json, 预览字节, 预览扩展名)。"""
    if len(data) > MAX_PETPACK_BYTES:
        raise ValueError("petpack 超过 14MB")
    entries = read_zip_entries(data)
    # 允许根目录或一层嵌套文件夹
    def find(fname):
        if fname in entries:
            return entries[fname]
        hits = [v for k, v in entries.items()
                if len(PurePosixPath(k).parts) == 2 and PurePosixPath(k).name == fname]
        return hits[0] if len(hits) == 1 else None

    for name in entries:
        base = PurePosixPath(name).name
        if base not in ALLOWED_PET_FILES or len(PurePosixPath(name).parts) > 2:
            raise ValueError(f"petpack 内含不允许的文件: {name}")
    pet_raw = find("pet.json")
    sheet = find("spritesheet.webp") or find("spritesheet.png")
    if pet_raw is None or sheet is None:
        raise ValueError("petpack 缺少 pet.json 或 spritesheet")
    pet = json.loads(pet_raw.decode("utf-8"))
    pet_id = str(pet.get("id", "")).strip().lower()
    if not ID_RE.match(pet_id):
        raise ValueError(f"pet.json id 不合法: {pet_id!r}")
    pet["id"] = pet_id
    if not (pet.get("displayName") or pet.get("name")):
        raise ValueError("pet.json 缺少 displayName/name")

    preview, ext = find("preview.webp"), "webp"
    if preview is None:
        preview, ext = find("preview.png"), "png"
    if preview is None:
        preview, ext = crop_first_cell(sheet), "webp"
    return pet, preview, ext


def crop_first_cell(sheet: bytes) -> bytes | None:
    """没有预览图时，用 Pillow 裁图集第一格；无 Pillow 则返回 None。"""
    try:
        from PIL import Image
    except ImportError:
        return None
    img = Image.open(io.BytesIO(sheet)).convert("RGBA")
    cell_w, cell_h = img.width // 8, img.height // 6
    if cell_w <= 0 or cell_h <= 0:
        return None
    buf = io.BytesIO()
    img.crop((0, 0, cell_w, cell_h)).save(buf, "WEBP", lossless=True)
    return buf.getvalue()


def catalog_entry(pet: dict, data: bytes, preview_ext: str) -> dict:
    return {
        "id": pet["id"],
        "name": pet.get("displayName") or pet.get("name"),
        "englishName": pet.get("englishName", pet["id"]),
        "aliases": pet.get("aliases", [pet["id"]]),
        "category": pet.get("category", "自定义"),
        "tags": pet.get("tags", []),
        "author": pet.get("author", "未知"),
        "source": pet.get("sourceUrl") or pet.get("source", ""),
        "license": pet.get("license", "Personal non-commercial use"),
        "version": str(pet.get("version", "1.0")),
        "sizeBytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "preview": f"previews/{pet['id']}.{preview_ext}",
        "download": f"pets/{pet['id']}.petpack",
    }


def collect_petpacks() -> tuple[list[tuple[str, bytes]], list[Path]]:
    """收集 incoming 里的 petpack：(来源名, 字节) 与已处理文件列表。"""
    found, processed = [], []
    if not INCOMING.is_dir():
        return found, processed
    for path in sorted(INCOMING.iterdir()):
        if not path.is_file() or path.name.startswith("."):
            continue
        if path.suffix.lower() == ".petpack":
            if path.stat().st_size <= MAX_PETPACK_BYTES:
                found.append((path.name, path.read_bytes()))
                processed.append(path)
            else:
                print(f"跳过超大文件: {path.name}")
        elif path.suffix.lower() == ".zip":
            if path.stat().st_size > MAX_ZIP_BYTES:
                print(f"跳过超大 zip: {path.name}")
                continue
            try:
                entries = read_zip_entries(path.read_bytes())
            except Exception as e:
                print(f"跳过无法读取的 zip {path.name}: {e}")
                continue
            packs = [(k, v) for k, v in entries.items()
                     if k.lower().endswith(".petpack")]
            if packs:
                found.extend(packs)
                processed.append(path)
            else:
                print(f"{path.name} 里没有 .petpack，跳过")
    return found, processed


def main() -> int:
    lib = find_library()
    pets_dir, previews_dir = lib / "pets", lib / "previews"
    pets_dir.mkdir(parents=True, exist_ok=True)
    previews_dir.mkdir(parents=True, exist_ok=True)
    catalog_path = lib / "catalog.json"
    catalog = {"version": 0, "pets": []}
    if catalog_path.is_file():
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    by_id = {p["id"]: p for p in catalog.get("pets", [])}

    packs, processed = collect_petpacks()
    if not packs:
        print("incoming/ 里没有可处理的宠物包，无需更新。")
        return 0

    added, updated, failed = [], [], []
    for source_name, data in packs:
        try:
            pet, preview, ext = parse_petpack(data)
        except Exception as e:
            failed.append(f"{source_name}: {e}")
            continue
        pet_id = pet["id"]
        (pets_dir / f"{pet_id}.petpack").write_bytes(data)
        if preview:
            # 清掉旧扩展名的预览，避免残留
            for old_ext in ("webp", "png"):
                old = previews_dir / f"{pet_id}.{old_ext}"
                if old_ext != ext and old.exists():
                    old.unlink()
            (previews_dir / f"{pet_id}.{ext}").write_bytes(preview)
        (updated if pet_id in by_id else added).append(pet_id)
        by_id[pet_id] = catalog_entry(pet, data, ext)

    for msg in failed:
        print(f"校验失败，已跳过 -> {msg}")
    if not added and not updated:
        print("没有成功导入的宠物包。")
        return 1

    catalog["version"] = int(catalog.get("version", 0)) + 1
    catalog["updatedAt"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    # 保持原有顺序，新宠物追加在后面
    old_order = [p["id"] for p in catalog.get("pets", [])]
    catalog["pets"] = [by_id[i] for i in old_order if i in by_id] + \
                      [by_id[i] for i in added]
    catalog_path.write_text(
        json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    for path in processed:  # 处理完删掉，避免重复导入
        path.unlink()
    print(f"完成：新增 {len(added)} 只 {added}，更新 {len(updated)} 只 {updated}，"
          f"目录共 {len(catalog['pets'])} 只，version={catalog['version']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
