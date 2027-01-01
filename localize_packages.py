"""Localize display-only fields in checksum-verified external JinSB JSON packages.

External scripts are data, never imported or executed.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlsplit

from sync import ROOT, Translator, iter_pref_strings, read_json, write_json, absolute_url

BASE = "https://firlefrantz.github.io/jinsb-de/"
REVISION = "prefs-de-v1"
LIMIT = 8 * 1024 * 1024
PACKAGE_DIR = ROOT / "public" / "packages"
CACHE_PATH = ROOT / "package-cache.json"
INDEX_PATH = ROOT / "public" / "repo.json"
TRANSLATION_PATH = ROOT / "translations.json"

# Hand-checked terminology for the reported Vietnamese Glasser settings.
GLASSER = {
    "Làm mờ hậu cảnh (%, 100 = nguyên hệ thống)": "Hintergrundunschärfe (%, 100 = Systemstandard)",
    "Độ trong suốt (%, 100 = hệ thống nguyên trạng, càng nhỏ càng mờ)": "Transparenz (%, 100 = Systemstandard, niedriger = undurchsichtiger)",
    "Làm mờ nền (0 = hệ thống nguyên trạng)": "Hintergrundabdunklung (0 = Systemstandard)",
    "Ẩn nền Dock": "Dock-Hintergrund ausblenden",
    "Điều chỉnh Dock": "Dock anpassen",
    "Điều chỉnh Trung tâm điều khiển (nền và nút)": "Kontrollzentrum anpassen (Hintergrund und Tasten)",
    "Điều chỉnh thư mục": "Ordner anpassen",
    "Điều chỉnh Thư viện ứng dụng": "App-Mediathek anpassen",
    "Điều chỉnh hộp tìm kiếm (thử nghiệm)": "Suchfeld anpassen (experimentell)",
    "Nó sẽ có hiệu lực trong khoảng 1 giây sau khi thanh trượt được sửa đổi và không cần phải đăng xuất. Các số 100/100/0 là nguyên bản của Apple, không có gì thay đổi. Việc ẩn nền Dock chỉ ẩn phần đáy kính mờ của Dock, còn các biểu tượng hiển thị như bình thường. Plug-in này chỉ có thể thay đổi \"công thức vật liệu\". Ba công tắc chính của hệ thống là Phản xạ / Khúc xạ / Viền kính và công tắc kính mờ cổ điển Dock trong ứng dụng gốc được ghi vào tệp ưu tiên chung của hệ thống. Plug-in jinsb không thể ghi chúng và chưa được cấy ghép. Nếu nó không hoạt động hoặc có vấn đề, vui lòng gửi [JS cn.glasser.jinsb] và nhật ký ở đầu Liquid Glass: cho tác giả.": "Die Änderungen werden etwa eine Sekunde nach dem Verstellen des Reglers wirksam; eine Abmeldung ist nicht erforderlich. 100/100/0 entsprechen den Apple-Originalwerten. Das Ausblenden des Dock-Hintergrunds betrifft nur dessen Milchglasfläche; die Symbole bleiben sichtbar. Dieses Plugin verändert lediglich die Materialdarstellung. Die drei Systemschalter für Reflexion, Lichtbrechung und Glaskanten sowie der klassische Milchglas-Schalter des Docks werden von der Original-App in die globalen Systemeinstellungen geschrieben. JinSB kann diese nicht schreiben; diese Funktionen wurden noch nicht portiert. Falls etwas nicht funktioniert, sende [JS cn.glasser.jinsb] und die Protokolle ab „Liquid Glass:“ an den Autor.",
}

def digest(data):
    return hashlib.sha256(data).hexdigest()

def key_for(p):
    data = [REVISION, p["id"], p["version"], p["sha256"].lower(),
            p.get("name"), p.get("description"), p.get("section")]
    return digest(json.dumps(data, ensure_ascii=False).encode("utf-8"))

def download(p):
    url = absolute_url(p["file"])
    checksum = p["sha256"].lower()
    if not re.fullmatch(r"[a-f0-9]{64}", checksum):
        raise ValueError("Invalid source checksum")
    for attempt in range(2):
        try:
            request = Request(url, headers={"User-Agent": "JinSB-DE/2.0"})
            with urlopen(request, timeout=25) as response:
                if urlsplit(response.geturl()).scheme != "https":
                    raise ValueError("Non-HTTPS redirect")
                data = response.read(LIMIT+1)
            if len(data) > LIMIT:
                raise ValueError("External package too large")
            if digest(data) != checksum:
                raise ValueError("Original checksum mismatch")
            obj = json.loads(data)
            if not isinstance(obj, dict):
                raise ValueError("Unknown package format")
            for k in ("id", "version"):
                if obj.get(k) != p[k]:
                    raise ValueError("Package identity mismatch: "+k)
            if not isinstance(obj.get("script"), str) or not obj["script"].strip():
                raise ValueError("Unknown script format")
            if p.get("author") and obj.get("author") != p["author"]:
                raise ValueError("Package author mismatch")
            return obj
        except (ValueError, KeyError, TypeError):
            raise
        except Exception:
            if attempt == 1: raise

def corrected_metadata(p):
    if p["id"] == "cn.glasser.jinsb":
        p["name"] = "Liquid Glass – Glasser"
        p["description"] = "Passt Liquid-Glass-Materialien, Transparenz und Unschärfe an."
    return p

def pref_strings(package):
    return [s for _, _, s in iter_pref_strings(package.get("prefs", []))]

def known_translation(p, s):
    if p["id"] == "cn.glasser.jinsb":
        return GLASSER.get(s)
    return None

def localized_package(original, listing, translate):
    output = copy.deepcopy(original)
    # These are display fields only. Never change ids, versions, authors,
    # keys, min/max/step/default, raw choice strings, or executable code.
    for field in ("name", "description", "section"):
        if isinstance(output.get(field), str) and isinstance(listing.get(field), str):
            output[field] = listing[field]
    for obj, field, s in iter_pref_strings(output.get("prefs", [])):
        known = known_translation(listing, s)
        obj[field] = known if known is not None else translate(s)
    # Reverse exactly the permitted changes and compare *the entire object*.
    check = copy.deepcopy(output)
    for field in ("name", "description", "section"):
        if field in original:
            check[field] = original[field]
    before = list(iter_pref_strings(original.get("prefs", [])))
    after = list(iter_pref_strings(check.get("prefs", [])))
    if len(before) != len(after):
        raise ValueError("Preference structure changed")
    for (_, old_field, old_value), (obj, new_field, _) in zip(before, after):
        if old_field != new_field:
            raise ValueError("Preference field changed")
        obj[new_field] = old_value
    if check != original:
        raise ValueError("Non-display package data changed")
    return output

def valid_cached(entry, path, p):
    if not isinstance(entry, dict) or not path.is_file():
        return False
    if entry.get("original_sha256") != p["sha256"].lower():
        return False
    data = path.read_bytes()
    if digest(data) != entry.get("localized_sha256"):
        return False
    try:
        obj = json.loads(data)
        return obj.get("id") == p["id"] and obj.get("version") == p["version"]
    except Exception:
        return False

def build(index, translations, previous, package_dir, downloader=download, translator_factory=Translator):
    result = copy.deepcopy(index)
    package_dir.mkdir(parents=True, exist_ok=True)
    pending = []
    reused = {}
    next_cache = {}
    failed = []
    for p in result["packages"]:
        corrected_metadata(p)
        if not p.get("file"):
            continue
        key = key_for(p)
        path = package_dir / (key + ".json")
        entry = previous.get(key)
        if valid_cached(entry, path, p):
            reused[key] = (p, entry, path)
        else:
            pending.append((key, p, path))

    def try_download(item):
        key, p, path = item
        try:
            return key, p, path, downloader(p), None
        except Exception as e:
            return key, p, path, None, type(e).__name__ + ": " + str(e)[:160]

    print(f"External packages: {len(pending)} to verify, {len(reused)} cached", flush=True)
    fresh = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        for key, p, path, original, error in pool.map(try_download, pending):
            if error:
                failed.append((p["id"], error))
                print(f"Original retained: {p['id']} ({error})", flush=True)
            else:
                fresh.append((key, p, path, original))

    tr = translator_factory(translations)
    strings = []
    for key, p, path, original in fresh:
        strings.extend(s for s in pref_strings(original) if known_translation(p, s) is None)
    tr.fill(list(dict.fromkeys(strings)))

    for key, p, path, original in fresh:
        try:
            localized = localized_package(original, p, tr)
            write_json(path, localized)
            entry = {
                "original_url": p["file"],
                "original_sha256": p["sha256"].lower(),
                "localized_sha256": digest(path.read_bytes()),
                "id": p["id"],
                "version": p["version"],
            }
            reused[key] = (p, entry, path)
        except Exception as e:
            failed.append((p["id"], str(e)[:160]))
            print(f"Original retained: {p['id']} ({e})", flush=True)

    for key, (p, entry, path) in reused.items():
        next_cache[key] = entry
        p["file"] = BASE + "packages/" + path.name
        p["sha256"] = entry["localized_sha256"]

    # Remove obsolete generated files only, not arbitrary local files.
    for path in package_dir.glob("*.json"):
        if re.fullmatch(r"[a-f0-9]{64}", path.stem) and path.stem not in next_cache:
            path.unlink()

    print(f"Localized {len(next_cache)} external packages; {len(failed)} retained original.", flush=True)
    return result, next_cache, failed

def main():
    index = read_json(INDEX_PATH)
    translations = read_json(TRANSLATION_PATH, {})
    previous = read_json(CACHE_PATH, {})
    result, cache, failures = build(index, translations, previous, PACKAGE_DIR)
    write_json(TRANSLATION_PATH, translations)
    write_json(CACHE_PATH, cache)
    write_json(INDEX_PATH, result)

if __name__ == "__main__":
    main()
