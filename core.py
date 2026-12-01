"""לוגיקת הליבה של הלאנצ'ר: בדיקות תקינות, רג'יסטרי, הורדה, חילוץ והפעלה."""

from __future__ import annotations

import ctypes
import hashlib
import json
import os
import re
import shutil
import ssl
import stat
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile
import zlib
from typing import Callable, Optional

import config

try:
    import winreg
except ImportError:  # מאפשר הרצת בדיקות גם בסביבות לא-Windows
    winreg = None  # type: ignore[assignment]


NICKNAME_PATTERN = re.compile(r"^[A-Za-z0-9_\[\]()$@.=]{3,20}$")
HOST_PATTERN = re.compile(r"^[A-Za-z0-9.-]+$")
IN_PROGRESS_MARKER = ".install_in_progress"
COMPLETE_MARKER = ".install_complete"
CLEAN_EDITION_MARKER = ".clean_edition"
ZIP_PART_FILENAME = "game_pack.zip.part"
CLEAN_ZIP_PART_FILENAME = "clean_game_pack.zip.part"
VOICE_PLUGIN_FILES = (
    "sampvoice.asi",
    "bass.dll",
    "bass_fx.dll",
    "vorbisFile.dll",
    "vorbisHooked.dll",
)


class LauncherError(Exception):
    """שגיאה צפויה עם הודעה ידידותית למשתמש."""


class DownloadCancelled(Exception):
    """המשתמש ביטל את ההורדה או ההתקנה."""


# --- בדיקת תקינות כינוי ---

def validate_nickname(nickname: str) -> tuple[bool, str]:
    """מאמת שהכינוי תקין עבור שרת SA-MP ומחזיר (תקין?, הודעה)."""
    nick = nickname.strip()
    if not nick:
        return False, "נא להזין כינוי."
    if len(nick) < 3:
        return False, "הכינוי חייב להכיל לפחות 3 תווים."
    if len(nick) > 20:
        return False, "הכינוי יכול להכיל עד 20 תווים."
    if any(ch.isspace() for ch in nick):
        return False, "הכינוי לא יכול להכיל רווחים."
    if not NICKNAME_PATTERN.match(nick):
        return False, "אותיות באנגלית, ספרות והתווים _ [ ] ( ) $ @ . = בלבד."
    return True, "כינוי תקין"


def parse_server_address(address: str, default_port: str = config.SERVER_PORT) -> tuple[str, str]:
    """מפרק כתובת שרת (IP או IP:Port) ומאמת פורט תקין."""
    cleaned = address.strip()
    if not cleaned:
        raise LauncherError("נא להזין כתובת שרת (IP:Port).")
    if any(ch.isspace() for ch in cleaned):
        raise LauncherError("כתובת השרת לא יכולה להכיל רווחים.")

    if ":" in cleaned:
        parts = cleaned.split(":")
        if len(parts) != 2:
            raise LauncherError("פורמט כתובת לא תקין. השתמש בפורמט IP:Port.")
        host, port = parts[0].strip(), parts[1].strip()
        if not port.isdigit() or not (1 <= int(port) <= 65535):
            raise LauncherError("הפורט חייב להיות מספר בין 1 ל-65535.")
    else:
        host, port = cleaned, str(default_port)

    if not host or not HOST_PATTERN.match(host):
        raise LauncherError("כתובת השרת מכילה תווים לא חוקיים.")

    return host, port


def validate_server_address(address: str) -> tuple[bool, str]:
    """מאמת כתובת שרת ומחזיר (תקין?, הודעה)."""
    try:
        host, port = parse_server_address(address)
        return True, f"{host}:{port}"
    except LauncherError as err:
        return False, str(err)


# --- ניהול רג'יסטרי (Windows) ---

def _read_reg_str(subkey: str, value_name: str, default: str = "") -> str:
    if winreg is None:
        return default
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, subkey, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, value_name)
            return str(val)
    except OSError:
        return default


def _write_reg_str(subkey: str, value_name: str, value: str) -> None:
    if winreg is None:
        return
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, subkey) as key:
        winreg.SetValueEx(key, value_name, 0, winreg.REG_SZ, value)


def get_saved_nickname() -> str:
    return _read_reg_str(config.SAMP_REG_KEY, "PlayerName", "")


def save_nickname(nickname: str) -> None:
    _write_reg_str(config.SAMP_REG_KEY, "PlayerName", nickname.strip())


def save_samp_gta_path(install_dir: str) -> None:
    """מגדיר ל-SA-MP היכן נמצא gta_sa.exe כדי למנוע שגיאה אצל שחקנים חדשים."""
    gta_exe = os.path.join(install_dir, "gta_sa.exe")
    _write_reg_str(config.SAMP_REG_KEY, "gta_sa_exe", gta_exe)


def get_saved_install_dir(default_dir: str = config.DEFAULT_INSTALL_DIR) -> str:
    saved = _read_reg_str(config.LAUNCHER_REG_KEY, "InstallDir", "").strip()
    return saved if saved else default_dir


def save_install_dir(install_dir: str) -> None:
    norm = os.path.normpath(os.path.abspath(install_dir))
    _write_reg_str(config.LAUNCHER_REG_KEY, "InstallDir", norm)
    add_gta_dir(norm)


def get_saved_gta_dirs(default_dir: str = config.DEFAULT_INSTALL_DIR) -> list[str]:
    """מחזיר רשימת תיקיות GTA שמורות למעבר מהיר בין התקנת השרת להתקנה אישית."""
    raw = _read_reg_str(config.LAUNCHER_REG_KEY, "GtaDirs", "").strip()
    dirs: list[str] = []
    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                dirs = [os.path.normpath(str(p)) for p in parsed if str(p).strip()]
        except json.JSONDecodeError:
            dirs = []

    active = get_saved_install_dir(default_dir)
    for candidate in (active, default_dir, config.CLEAN_INSTALL_DIR):
        if candidate:
            norm_c = os.path.normpath(candidate)
            if not any(os.path.normcase(d) == os.path.normcase(norm_c) for d in dirs):
                dirs.append(norm_c)
    return dirs


def get_saved_edition(default_edition: str = "modded") -> str:
    saved = _read_reg_str(config.LAUNCHER_REG_KEY, "GameEdition", "").strip()
    return saved if saved in ("modded", "clean") else default_edition


def save_edition(edition: str) -> None:
    if edition in ("modded", "clean"):
        _write_reg_str(config.LAUNCHER_REG_KEY, "GameEdition", edition)


def save_gta_dirs(dirs: list[str]) -> None:
    deduped: list[str] = []
    for d in dirs:
        norm = os.path.normpath(d)
        if norm and not any(os.path.normcase(x) == os.path.normcase(norm) for x in deduped):
            deduped.append(norm)
    _write_reg_str(config.LAUNCHER_REG_KEY, "GtaDirs", json.dumps(deduped, ensure_ascii=False))


def add_gta_dir(install_dir: str) -> list[str]:
    dirs = get_saved_gta_dirs()
    norm = os.path.normpath(install_dir)
    if not any(os.path.normcase(d) == os.path.normcase(norm) for d in dirs):
        dirs.append(norm)
    try:
        save_gta_dirs(dirs)
    except OSError:
        pass
    return dirs


def remove_gta_dir(install_dir: str, default_dir: str = config.DEFAULT_INSTALL_DIR) -> list[str]:
    norm = os.path.normpath(install_dir)
    dirs = [d for d in get_saved_gta_dirs(default_dir) if os.path.normcase(d) != os.path.normcase(norm)]
    if not dirs:
        dirs = [os.path.normpath(default_dir)]
    try:
        save_gta_dirs(dirs)
    except OSError:
        pass
    return dirs


def get_saved_launch_mode(default_mode: str = "client") -> str:
    saved = _read_reg_str(config.LAUNCHER_REG_KEY, "LaunchMode", "").strip()
    return saved if saved in ("client", "direct") else default_mode


def save_launch_mode(mode: str) -> None:
    if mode in ("client", "direct"):
        _write_reg_str(config.LAUNCHER_REG_KEY, "LaunchMode", mode)


def get_saved_server_address(default_address: str = "") -> str:
    saved = _read_reg_str(config.LAUNCHER_REG_KEY, "ServerAddress", "").strip()
    return saved if saved else default_address


def save_server_address(address: str) -> None:
    _write_reg_str(config.LAUNCHER_REG_KEY, "ServerAddress", address.strip())


# --- בדיקת מצב התקנה ומקום בדיסק ---

def get_exe_paths(install_dir: str) -> tuple[str, str]:
    return (
        os.path.join(install_dir, "samp.exe"),
        os.path.join(install_dir, "gta_sa.exe"),
    )


def is_game_installed(install_dir: str) -> bool:
    """בודק שהמשחק מותקן במלואו ושהתקנה קודמת לא נקטעה באמצע."""
    if not install_dir:
        return False
    in_progress = os.path.exists(os.path.join(install_dir, IN_PROGRESS_MARKER))
    if in_progress:
        return False
    samp_exe, gta_exe = get_exe_paths(install_dir)
    return os.path.isfile(samp_exe) and os.path.isfile(gta_exe)


def is_gta_present(install_dir: str) -> bool:
    """בודק אם קיים gta_sa.exe בתיקייה (גם אם samp.exe חסר)."""
    if not install_dir:
        return False
    _, gta_exe = get_exe_paths(install_dir)
    return os.path.isfile(gta_exe)


def is_clean_edition_dir(install_dir: str) -> bool:
    """בודק אם התיקייה מסומנת כגרסה נקייה (שבה SAMP Voice אינו נתמך)."""
    if not install_dir:
        return False
    if os.path.isfile(os.path.join(install_dir, CLEAN_EDITION_MARKER)):
        return True
    try:
        return os.path.normcase(os.path.abspath(install_dir)) == os.path.normcase(
            os.path.abspath(config.CLEAN_INSTALL_DIR)
        )
    except Exception:
        return False


def is_voice_installed(install_dir: str) -> bool:
    """בודק אם תוסף SAMP Voice מותקן בתיקיית המשחק."""
    if not install_dir:
        return False
    return (
        os.path.isfile(os.path.join(install_dir, "sampvoice.asi"))
        and os.path.isfile(os.path.join(install_dir, "bass.dll"))
    )


def has_any_voice_files(install_dir: str) -> bool:
    """בודק אם קיימים קבצים כלשהם של תוסף SAMP Voice בתיקייה."""
    if not install_dir or not os.path.isdir(install_dir):
        return False
    return any(os.path.isfile(os.path.join(install_dir, name)) for name in VOICE_PLUGIN_FILES)


def check_system_drivers() -> dict[str, bool]:
    """בודק אם דרייברי 32-bit הנדרשים ל-GTA ו-Voice (VC++ ו-DirectX 9) קיימים במערכת."""
    windir = os.environ.get("WINDIR", r"C:\Windows")
    syswow64 = os.path.join(windir, "SysWOW64")
    sys_dir = syswow64 if os.path.isdir(syswow64) else os.path.join(windir, "System32")

    vc_ok = (
        os.path.isfile(os.path.join(sys_dir, "vcruntime140.dll"))
        and os.path.isfile(os.path.join(sys_dir, "msvcp140.dll"))
    )
    dx_ok = os.path.isfile(os.path.join(sys_dir, "d3dx9_43.dll"))
    return {"vc_ok": vc_ok, "dx_ok": dx_ok, "all_ok": vc_ok and dx_ok}


def is_url_configured(url: str) -> bool:
    cleaned = url.strip()
    return bool(cleaned) and not cleaned.startswith("https://example.com")


def has_partial_download(install_dir: str) -> bool:
    return (
        os.path.isfile(os.path.join(install_dir, ZIP_PART_FILENAME))
        or os.path.isfile(os.path.join(install_dir, CLEAN_ZIP_PART_FILENAME))
    )


def _get_existing_ancestor(path: str) -> str:
    current = os.path.abspath(path)
    while current and not os.path.exists(current):
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    return current


def get_free_space_bytes(path: str) -> int:
    ancestor = _get_existing_ancestor(path)
    return shutil.disk_usage(ancestor).free


def ensure_disk_space(install_dir: str, required_bytes: int) -> None:
    free_bytes = get_free_space_bytes(install_dir)
    if free_bytes < required_bytes:
        raise LauncherError(
            f"אין מספיק מקום פנוי בכונן.\n"
            f"נדרש: {format_bytes(required_bytes)} | פנוי: {format_bytes(free_bytes)}"
        )


def format_bytes(num_bytes: float) -> str:
    if num_bytes < 1024:
        return f"{int(num_bytes)} B"
    if num_bytes < 1024 ** 2:
        return f"{num_bytes / 1024:.1f} KB"
    if num_bytes < 1024 ** 3:
        return f"{num_bytes / (1024 ** 2):.1f} MB"
    return f"{num_bytes / (1024 ** 3):.2f} GB"


def format_eta(seconds: Optional[float]) -> str:
    if seconds is None or seconds < 0:
        return "--:--"
    total_sec = int(seconds)
    mins, secs = divmod(total_sec, 60)
    hours, mins = divmod(mins, 60)
    if hours > 0:
        return f"{hours}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


# --- הורדה, אימות וחילוץ ---

ProgressCallback = Callable[[int, int, float, Optional[float]], None]
ExtractProgressCallback = Callable[[int, int], None]


def _get_bundled_ca_path() -> Optional[str]:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    candidate = os.path.join(base, "certs", "cacert.pem")
    return candidate if os.path.isfile(candidate) else None


def _build_ssl_context() -> ssl.SSLContext:
    """בונה הקשר SSL עם חבילת תעודות שורש מוטמעת + תעודות Windows למניעת שגיאות אימות."""
    ca_path = _get_bundled_ca_path()
    ctx = ssl.create_default_context(cafile=ca_path) if ca_path else ssl.create_default_context()
    try:
        ctx.load_default_certs()
    except Exception:
        pass
    return ctx


def _is_ssl_cert_error(err: urllib.error.URLError) -> bool:
    reason = getattr(err, "reason", None)
    if isinstance(reason, ssl.SSLCertVerificationError):
        return True
    return "CERTIFICATE_VERIFY_FAILED" in str(reason) or "unable to get local issuer certificate" in str(err)


def _download_with_windows_curl(
    url: str,
    dest_part_path: str,
    install_dir_for_space_check: Optional[str],
    progress_cb: Optional[ProgressCallback],
    cancel_event: Optional[threading.Event],
    timeout: int,
    user_agent: str,
) -> int:
    """גיבוי מאובטח דרך curl.exe של Windows (SChannel) במקרה של שרשרת תעודות חסרה ב-OpenSSL."""
    curl_bin = shutil.which("curl.exe")
    if not curl_bin:
        raise LauncherError("אימות תעודת ה-SSL נכשל ו-curl.exe אינו זמין במערכת.")

    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    total_size = 0
    try:
        head_proc = subprocess.run(
            [curl_bin, "-s", "-I", "-L", "--connect-timeout", str(timeout), "-A", user_agent, url],
            capture_output=True,
            text=True,
            timeout=timeout + 10,
            creationflags=creation_flags,
        )
        for line in head_proc.stdout.splitlines():
            low = line.lower()
            if low.startswith("content-length:"):
                val = line.split(":", 1)[1].strip()
                if val.isdigit():
                    total_size = int(val)
    except Exception:
        total_size = 0

    existing_size = os.path.getsize(dest_part_path) if os.path.exists(dest_part_path) else 0
    if install_dir_for_space_check and total_size > 0:
        needed = max(0, total_size - existing_size) + int(total_size * 1.25)
        ensure_disk_space(install_dir_for_space_check, needed)

    cmd = [
        curl_bin,
        "-L",
        "-f",
        "-s",
        "-S",
        "-C",
        "-",
        "--retry",
        "2",
        "--connect-timeout",
        str(timeout),
        "-A",
        user_agent,
        "-o",
        dest_part_path,
        url,
    ]
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        creationflags=creation_flags,
    )

    start_time = time.monotonic()
    while proc.poll() is None:
        if cancel_event is not None and cancel_event.is_set():
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()
            raise DownloadCancelled()

        cur_size = os.path.getsize(dest_part_path) if os.path.exists(dest_part_path) else 0
        if progress_cb:
            elapsed = max(time.monotonic() - start_time, 0.001)
            session_bytes = max(0, cur_size - existing_size)
            speed = session_bytes / elapsed
            eta = ((total_size - cur_size) / speed) if (total_size > cur_size and speed > 0) else None
            progress_cb(cur_size, total_size, speed, eta)
        time.sleep(0.15)

    _, stderr = proc.communicate()
    if proc.returncode != 0:
        err_detail = (stderr or "").strip() or f"curl exit code {proc.returncode}"
        raise LauncherError(f"לא ניתן להתחבר לשרת ההורדות:\n{err_detail}")

    final_size = os.path.getsize(dest_part_path) if os.path.exists(dest_part_path) else 0
    if progress_cb:
        elapsed = max(time.monotonic() - start_time, 0.001)
        speed = max(0, final_size - existing_size) / elapsed
        progress_cb(final_size, total_size or final_size, speed, 0.0)
    return final_size


def download_file(
    url: str,
    dest_part_path: str,
    install_dir_for_space_check: Optional[str] = None,
    progress_cb: Optional[ProgressCallback] = None,
    cancel_event: Optional[threading.Event] = None,
    timeout: int = config.DOWNLOAD_TIMEOUT_SEC,
    chunk_size: int = config.DOWNLOAD_CHUNK_SIZE,
    user_agent: str = config.USER_AGENT,
) -> int:
    """מוריד קובץ בצורה יציבה עם תמיכה ב-Resume, ביטול, ומניעת הצפת GUI."""
    if url.strip().startswith("https://example.com"):
        raise LauncherError(
            "כתובת ההורדה עדיין מוגדרת כ-example.com.\n"
            "יש לעדכן את GAME_ZIP_URL בקובץ config.py."
        )

    os.makedirs(os.path.dirname(os.path.abspath(dest_part_path)), exist_ok=True)
    existing_size = os.path.getsize(dest_part_path) if os.path.exists(dest_part_path) else 0
    ssl_ctx = _build_ssl_context()

    def _open_request(resume_from: int):
        headers = {"User-Agent": user_agent}
        if resume_from > 0:
            headers["Range"] = f"bytes={resume_from}-"
        req = urllib.request.Request(url, headers=headers)
        return urllib.request.urlopen(req, timeout=timeout, context=ssl_ctx)

    try:
        try:
            resp = _open_request(existing_size)
        except urllib.error.HTTPError as err:
            if err.code == 416 and existing_size > 0:
                content_range = (err.headers.get("Content-Range") or "") if err.headers else ""
                if content_range.startswith("bytes */"):
                    total_str = content_range.split("/", 1)[1].strip()
                    if total_str.isdigit() and int(total_str) == existing_size:
                        if progress_cb:
                            progress_cb(existing_size, existing_size, 0.0, 0.0)
                        return existing_size
                # הקובץ המקומי שונה או גדול מהגודל בשרת — מתחילים נקי
                existing_size = 0
                if os.path.exists(dest_part_path):
                    os.remove(dest_part_path)
                resp = _open_request(0)
            else:
                raise
    except urllib.error.HTTPError as err:
        raise LauncherError(f"שרת ההורדות החזיר שגיאה (HTTP {err.code}).") from err
    except urllib.error.URLError as err:
        if _is_ssl_cert_error(err) and shutil.which("curl.exe"):
            return _download_with_windows_curl(
                url=url,
                dest_part_path=dest_part_path,
                install_dir_for_space_check=install_dir_for_space_check,
                progress_cb=progress_cb,
                cancel_event=cancel_event,
                timeout=timeout,
                user_agent=user_agent,
            )
        raise LauncherError(f"לא ניתן להתחבר לשרת ההורדות:\n{err.reason}") from err

    with resp:
        status = getattr(resp, "status", 200)
        content_type = (resp.headers.get("Content-Type") or "").lower()
        if "text/html" in content_type:
            raise LauncherError(
                "הקישור החזיר דף אינטרנט (HTML) במקום קובץ ZIP.\n"
                "וודא שהקישור ב-GAME_ZIP_URL הוא קישור הורדה ישיר (Direct Download)."
            )

        resuming = (status == 206 and existing_size > 0)
        mode = "ab" if resuming else "wb"
        downloaded = existing_size if resuming else 0

        content_length_hdr = resp.headers.get("Content-Length")
        remaining_length = int(content_length_hdr) if content_length_hdr and content_length_hdr.isdigit() else 0
        total_size = (downloaded + remaining_length) if remaining_length > 0 else 0

        if install_dir_for_space_check and total_size > 0:
            # צריך מקום להורדה שנותרה + מקום משוער לחילוץ (~1.25x מגודל ה-ZIP)
            needed = max(0, total_size - downloaded) + int(total_size * 1.25)
            ensure_disk_space(install_dir_for_space_check, needed)

        start_time = time.monotonic()
        session_bytes = 0
        last_report_time = 0.0

        with open(dest_part_path, mode) as out_file:
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    raise DownloadCancelled()

                chunk = resp.read(chunk_size)
                if not chunk:
                    break

                out_file.write(chunk)
                chunk_len = len(chunk)
                downloaded += chunk_len
                session_bytes += chunk_len

                now = time.monotonic()
                if progress_cb and (now - last_report_time >= 0.1):
                    elapsed = max(now - start_time, 0.001)
                    speed = session_bytes / elapsed
                    eta = ((total_size - downloaded) / speed) if (total_size > downloaded and speed > 0) else None
                    progress_cb(downloaded, total_size, speed, eta)
                    last_report_time = now

        if progress_cb:
            elapsed = max(time.monotonic() - start_time, 0.001)
            speed = session_bytes / elapsed
            progress_cb(downloaded, total_size or downloaded, speed, 0.0)

    return downloaded


def verify_sha256(
    file_path: str,
    expected_hex: str,
    cancel_event: Optional[threading.Event] = None,
) -> None:
    expected = expected_hex.strip().lower()
    if not expected:
        return

    hasher = hashlib.sha256()
    with open(file_path, "rb") as f:
        while True:
            if cancel_event is not None and cancel_event.is_set():
                raise DownloadCancelled()
            block = f.read(1024 * 1024)
            if not block:
                break
            hasher.update(block)

    actual = hasher.hexdigest().lower()
    if actual != expected:
        raise LauncherError(
            "קובץ ההתקנה שהורד פגום או לא תואם לחתימת השרת (SHA-256 שגוי).\n"
            "נסה להפעיל התקנה מחדש."
        )


ROOT_MARKERS = ("samp.exe", "gta_sa.exe", "sampvoice.asi", "dxwebsetup.exe")


def _detect_strip_prefix(infos: list[zipfile.ZipInfo]) -> str:
    """אם כל ה-ZIP ארוז בתוך תיקיית-על אחת שמכילה קבצי יעד מוכרים, מוריד אותה."""
    file_parts: list[list[str]] = []
    for info in infos:
        if info.is_dir():
            continue
        parts = [p for p in info.filename.replace("\\", "/").split("/") if p]
        if parts:
            file_parts.append(parts)

    if not file_parts:
        return ""

    first_dirs = {parts[0] for parts in file_parts if len(parts) > 1}
    has_root_files = any(len(parts) == 1 for parts in file_parts)
    if has_root_files or len(first_dirs) != 1:
        return ""

    top_dir = next(iter(first_dirs))
    top_level_names = {parts[1].lower() for parts in file_parts if len(parts) == 2}
    if any(marker in top_level_names for marker in ROOT_MARKERS):
        return top_dir + "/"
    return ""


def _make_writable(path: str) -> None:
    """מסיר סימון Read-Only / Hidden ב-Windows כדי לאפשר עדכון של קבצים קיימים."""
    if not os.path.exists(path):
        return
    try:
        ctypes.windll.kernel32.SetFileAttributesW(path, 0x80)  # FILE_ATTRIBUTE_NORMAL
    except Exception:
        pass
    try:
        os.chmod(path, stat.S_IWRITE)
    except OSError:
        pass


def _file_matches_zip_info(path: str, info: zipfile.ZipInfo) -> bool:
    """בודק אם קובץ קיים זהה לחלוטין לקובץ שבאריזת ה-ZIP (למקרה שקובץ גופן נעול לקריאה בלבד)."""
    try:
        if os.path.getsize(path) != info.file_size:
            return False
        crc = 0
        with open(path, "rb") as f:
            while True:
                chunk = f.read(1024 * 1024)
                if not chunk:
                    break
                crc = zlib.crc32(chunk, crc)
        return (crc & 0xFFFFFFFF) == (info.CRC & 0xFFFFFFFF)
    except OSError:
        return False


def extract_zip_with_progress(
    zip_path: str,
    install_dir: str,
    progress_cb: Optional[ExtractProgressCallback] = None,
    cancel_event: Optional[threading.Event] = None,
) -> None:
    """מחלץ ZIP בבטחה (נגד Zip Slip), מדווח התקדמות, ומטפל בתיקייה מקוננת."""
    os.makedirs(install_dir, exist_ok=True)
    real_install_dir = os.path.realpath(install_dir)

    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            infos = zf.infolist()
            strip_prefix = _detect_strip_prefix(infos)
            total_bytes = sum(info.file_size for info in infos if not info.is_dir())
            extracted_bytes = 0
            last_report_time = 0.0

            for info in infos:
                if cancel_event is not None and cancel_event.is_set():
                    raise DownloadCancelled()

                rel_name = info.filename.replace("\\", "/")
                if strip_prefix and rel_name.startswith(strip_prefix):
                    rel_name = rel_name[len(strip_prefix):]
                rel_name = rel_name.lstrip("/")
                if not rel_name:
                    continue

                target_path = os.path.realpath(os.path.join(real_install_dir, rel_name))
                if target_path != real_install_dir and not target_path.startswith(real_install_dir + os.sep):
                    raise LauncherError("קובץ ה-ZIP מכיל נתיב לא חוקי (אבטחה).")

                if info.is_dir():
                    os.makedirs(target_path, exist_ok=True)
                    continue

                os.makedirs(os.path.dirname(target_path), exist_ok=True)
                _make_writable(target_path)
                try:
                    with zf.open(info, "r") as src, open(target_path, "wb") as dst:
                        while True:
                            if cancel_event is not None and cancel_event.is_set():
                                raise DownloadCancelled()
                            chunk = src.read(128 * 1024)
                            if not chunk:
                                break
                            dst.write(chunk)
                            extracted_bytes += len(chunk)

                            now = time.monotonic()
                            if progress_cb and (now - last_report_time >= 0.08):
                                progress_cb(extracted_bytes, total_bytes)
                                last_report_time = now
                except PermissionError as err:
                    if os.path.exists(target_path) and _file_matches_zip_info(target_path, info):
                        extracted_bytes += info.file_size
                        if progress_cb:
                            progress_cb(extracted_bytes, total_bytes)
                        continue
                    raise LauncherError(
                        f"לא ניתן להחליף את הקובץ כי הוא נעול או בשימוש:\n{target_path}\n\n"
                        f"סגור את GTA / SA-MP (או בחר תיקיית התקנה חדשה) ונסה שוב."
                    ) from err

            if progress_cb:
                progress_cb(total_bytes, total_bytes)
    except zipfile.BadZipFile as err:
        raise LauncherError(
            "קובץ ההורדה אינו ארכיון ZIP תקין או שהוא פגום."
        ) from err


# --- תהליך ההתקנה המלא, תוסף Voice, דרייברים והפעלה ---

def _download_verify_extract(
    url: str,
    part_path: str,
    target_dir: str,
    expected_sha256: str = "",
    stage_prefix: str = "",
    on_stage: Optional[Callable[[str], None]] = None,
    on_download_progress: Optional[ProgressCallback] = None,
    on_extract_progress: Optional[ExtractProgressCallback] = None,
    cancel_event: Optional[threading.Event] = None,
    check_space: bool = True,
) -> None:
    """מוריד, מאמת SHA-256 ומחלץ חבילת ZIP בצורה מאוחדת ונקייה."""
    def emit_stage(name: str) -> None:
        if on_stage:
            on_stage(f"{stage_prefix}{name}")

    emit_stage("downloading")
    download_file(
        url=url,
        dest_part_path=part_path,
        install_dir_for_space_check=target_dir if check_space else None,
        progress_cb=on_download_progress,
        cancel_event=cancel_event,
    )

    if expected_sha256.strip():
        emit_stage("verifying")
        try:
            verify_sha256(part_path, expected_sha256, cancel_event=cancel_event)
        except LauncherError:
            if os.path.exists(part_path):
                os.remove(part_path)
            raise

    emit_stage("extracting")
    extract_zip_with_progress(
        zip_path=part_path,
        install_dir=target_dir,
        progress_cb=on_extract_progress,
        cancel_event=cancel_event,
    )

    if os.path.exists(part_path):
        os.remove(part_path)


def install_voice_pack(
    install_dir: str,
    url: str = config.VOICE_ZIP_URL,
    expected_sha256: str = config.VOICE_ZIP_SHA256,
    on_stage: Optional[Callable[[str], None]] = None,
    on_download_progress: Optional[ProgressCallback] = None,
    on_extract_progress: Optional[ExtractProgressCallback] = None,
    cancel_event: Optional[threading.Event] = None,
) -> None:
    """מתקין או מעדכן את תוסף SAMP Voice בתוך תיקיית המשחק שנבחרה."""
    if is_clean_edition_dir(install_dir):
        raise LauncherError(
            "לא ניתן להתקין SAMP Voice בגרסה הנקייה.\n"
            "התוסף נתמך רק בגרסה המשופרת ועלול לגרום לקריסה בגרסה הנקייה."
        )
    if not is_gta_present(install_dir):
        raise LauncherError("לא ניתן להתקין SAMP Voice כי gta_sa.exe לא נמצא בתיקייה שנבחרה.")

    part_path = os.path.join(install_dir, "voice_pack.zip.part")
    _download_verify_extract(
        url=url,
        part_path=part_path,
        target_dir=install_dir,
        expected_sha256=expected_sha256,
        stage_prefix="voice_",
        on_stage=on_stage,
        on_download_progress=on_download_progress,
        on_extract_progress=on_extract_progress,
        cancel_event=cancel_event,
        check_space=False,
    )

    if not is_voice_installed(install_dir):
        raise LauncherError(
            "חילוץ ה-Voice הסתיים, אך הקבצים sampvoice.asi או bass.dll לא נמצאו בתיקייה."
        )


def uninstall_voice_pack(install_dir: str) -> list[str]:
    """מסיר את קבצי תוסף SAMP Voice מתיקיית המשחק שנבחרה."""
    if not install_dir or not os.path.isdir(install_dir):
        raise LauncherError("תיקיית המשחק שנבחרה אינה קיימת.")

    removed: list[str] = []
    for fname in VOICE_PLUGIN_FILES:
        fpath = os.path.join(install_dir, fname)
        if os.path.isfile(fpath):
            _make_writable(fpath)
            try:
                os.remove(fpath)
                removed.append(fname)
            except PermissionError as err:
                raise LauncherError(
                    f"לא ניתן למחוק את הקובץ כי המשחק פועל או שהקובץ נעול:\n{fpath}\n\n"
                    f"סגור את GTA / SA-MP ונסה שוב."
                ) from err

    return removed


def install_game(
    install_dir: str,
    url: Optional[str] = None,
    expected_sha256: Optional[str] = None,
    edition: str = "modded",
    install_voice: bool = True,
    voice_url: str = config.VOICE_ZIP_URL,
    voice_sha256: str = config.VOICE_ZIP_SHA256,
    on_stage: Optional[Callable[[str], None]] = None,
    on_download_progress: Optional[ProgressCallback] = None,
    on_extract_progress: Optional[ExtractProgressCallback] = None,
    cancel_event: Optional[threading.Event] = None,
    force_reinstall: bool = False,
) -> None:
    """מתקין את המשחק (משופרת או נקייה) עם סמני מצב, תמיכה ב-Voice לגרסה המשופרת ורג'יסטרי."""
    if edition not in ("modded", "clean"):
        raise LauncherError(f"סוג התקנה לא מוכר: {edition}")

    is_clean = (edition == "clean")
    target_url = (config.CLEAN_GAME_ZIP_URL if is_clean else config.GAME_ZIP_URL) if url is None else url
    target_sha = (config.CLEAN_GAME_ZIP_SHA256 if is_clean else config.GAME_ZIP_SHA256) if expected_sha256 is None else expected_sha256
    min_gb = config.CLEAN_MIN_FREE_SPACE_GB if is_clean else config.MIN_FREE_SPACE_GB
    part_filename = CLEAN_ZIP_PART_FILENAME if is_clean else ZIP_PART_FILENAME
    if is_clean:
        install_voice = False

    os.makedirs(install_dir, exist_ok=True)
    try:
        save_install_dir(install_dir)
        save_edition(edition)
    except OSError:
        pass

    if force_reinstall:
        for marker in (COMPLETE_MARKER, IN_PROGRESS_MARKER):
            mpath = os.path.join(install_dir, marker)
            if os.path.exists(mpath):
                os.remove(mpath)

    min_bytes = int(min_gb * (1024 ** 3))
    ensure_disk_space(install_dir, min_bytes)

    in_progress_path = os.path.join(install_dir, IN_PROGRESS_MARKER)
    complete_path = os.path.join(install_dir, COMPLETE_MARKER)
    clean_marker_path = os.path.join(install_dir, CLEAN_EDITION_MARKER)
    part_path = os.path.join(install_dir, part_filename)

    if force_reinstall and os.path.exists(part_path):
        os.remove(part_path)

    with open(in_progress_path, "w", encoding="utf-8") as f:
        f.write("installing")
    if os.path.exists(complete_path):
        os.remove(complete_path)

    _download_verify_extract(
        url=target_url,
        part_path=part_path,
        target_dir=install_dir,
        expected_sha256=target_sha,
        stage_prefix="",
        on_stage=on_stage,
        on_download_progress=on_download_progress,
        on_extract_progress=on_extract_progress,
        cancel_event=cancel_event,
        check_space=True,
    )

    samp_exe, gta_exe = get_exe_paths(install_dir)
    if not os.path.isfile(samp_exe) or not os.path.isfile(gta_exe):
        raise LauncherError(
            "החילוץ הסתיים, אך הקבצים samp.exe או gta_sa.exe לא נמצאו בתיקייה.\n"
            "בדוק שמבנה חבילת ה-ZIP מכיל אותם."
        )

    if is_clean:
        with open(clean_marker_path, "w", encoding="utf-8") as f:
            f.write("clean")
    elif os.path.exists(clean_marker_path):
        os.remove(clean_marker_path)

    if install_voice and is_url_configured(voice_url):
        install_voice_pack(
            install_dir=install_dir,
            url=voice_url,
            expected_sha256=voice_sha256,
            on_stage=on_stage,
            on_download_progress=on_download_progress,
            on_extract_progress=on_extract_progress,
            cancel_event=cancel_event,
        )

    if os.path.exists(in_progress_path):
        os.remove(in_progress_path)
    with open(complete_path, "w", encoding="utf-8") as f:
        f.write("ok")

    save_samp_gta_path(install_dir)


def _find_local_driver_dir() -> Optional[str]:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    candidate = os.path.join(base_dir, "Samp Files", "Driver")
    if os.path.isdir(candidate):
        return candidate
    return None


def _run_elevated_and_wait(exe_path: str, params: str, cwd: str) -> int:
    """מפעיל קובץ עם הרשאות מנהל (UAC) וממתין לסיומו כדי למנוע שגיאת WinError 740."""
    import ctypes.wintypes as wintypes

    class SHELLEXECUTEINFOW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("fMask", wintypes.ULONG),
            ("hwnd", wintypes.HWND),
            ("lpVerb", wintypes.LPCWSTR),
            ("lpFile", wintypes.LPCWSTR),
            ("lpParameters", wintypes.LPCWSTR),
            ("lpDirectory", wintypes.LPCWSTR),
            ("nShow", ctypes.c_int),
            ("hInstApp", wintypes.HINSTANCE),
            ("lpIDList", ctypes.c_void_p),
            ("lpClass", wintypes.LPCWSTR),
            ("hkeyClass", wintypes.HKEY),
            ("dwHotKey", wintypes.DWORD),
            ("hIcon", wintypes.HANDLE),
            ("hProcess", wintypes.HANDLE),
        ]

    SEE_MASK_NOCLOSEPROCESS = 0x00000040
    SW_SHOWNORMAL = 1
    INFINITE = 0xFFFFFFFF
    ERROR_CANCELLED = 1223

    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    sei = SHELLEXECUTEINFOW()
    sei.cbSize = ctypes.sizeof(SHELLEXECUTEINFOW)
    sei.fMask = SEE_MASK_NOCLOSEPROCESS
    sei.lpVerb = "runas"
    sei.lpFile = exe_path
    sei.lpParameters = params
    sei.lpDirectory = cwd
    sei.nShow = SW_SHOWNORMAL

    if not shell32.ShellExecuteExW(ctypes.byref(sei)):
        err_code = ctypes.get_last_error()
        if err_code == ERROR_CANCELLED:
            raise LauncherError("התקנת הדרייברים בוטלה — יש לאשר הרשאות מנהל מערכת (UAC).")
        raise LauncherError(f"לא ניתן להפעיל את מתקין הדרייברים (שגיאה {err_code}).")

    exit_code = wintypes.DWORD(0)
    if sei.hProcess:
        try:
            kernel32.WaitForSingleObject(sei.hProcess, INFINITE)
            kernel32.GetExitCodeProcess(sei.hProcess, ctypes.byref(exit_code))
        finally:
            kernel32.CloseHandle(sei.hProcess)
    return int(exit_code.value)


def install_drivers(
    url: str = config.DRIVERS_ZIP_URL,
    expected_sha256: str = config.DRIVERS_ZIP_SHA256,
    on_stage: Optional[Callable[[str], None]] = None,
    on_download_progress: Optional[ProgressCallback] = None,
    on_extract_progress: Optional[ExtractProgressCallback] = None,
    cancel_event: Optional[threading.Event] = None,
) -> None:
    """מתקין רכיבי מערכת (VC++, DirectX 9 ו-DirectPlay) עם בקשת הרשאות מנהל (UAC)."""
    local_dir = _find_local_driver_dir()
    temp_ctx = None
    runner_bat = None
    try:
        if local_dir:
            driver_root = local_dir
        else:
            temp_ctx = tempfile.TemporaryDirectory(prefix="samp_drivers_")
            driver_root = temp_ctx.name
            part_path = os.path.join(driver_root, "drivers.zip.part")
            _download_verify_extract(
                url=url,
                part_path=part_path,
                target_dir=driver_root,
                expected_sha256=expected_sha256,
                stage_prefix="drivers_",
                on_stage=on_stage,
                on_download_progress=on_download_progress,
                on_extract_progress=on_extract_progress,
                cancel_event=cancel_event,
                check_space=False,
            )

        if on_stage:
            on_stage("drivers_running")

        vc_bat = os.path.join(driver_root, "Visual C", "install_all.bat")
        dx_exe = os.path.join(driver_root, "dxwebsetup.exe")

        if not os.path.isfile(vc_bat) and not os.path.isfile(dx_exe):
            raise LauncherError("לא נמצאו קבצי התקנה של Visual C++ או DirectX.")

        lines = ["@echo off", "echo Installing SA-MP system components..."]
        if os.path.isfile(vc_bat):
            lines.append(f'cd /d "{os.path.dirname(vc_bat)}"')
            lines.append(f'call "{vc_bat}"')
        if os.path.isfile(dx_exe):
            lines.append(f'cd /d "{driver_root}"')
            lines.append(f'"{dx_exe}" /Q')
        lines.append("echo Enabling DirectPlay (for GTA:SA compatibility)...")
        lines.append("dism /online /Enable-Feature /FeatureName:DirectPlay /All /NoRestart >nul 2>&1")

        fd, runner_bat = tempfile.mkstemp(prefix="samp_drivers_run_", suffix=".bat")
        os.close(fd)
        with open(runner_bat, "wb") as f:
            f.write(("\r\n".join(lines) + "\r\n").encode("utf-8"))

        _run_elevated_and_wait("cmd.exe", f'/c "{runner_bat}"', driver_root)
    finally:
        if runner_bat and os.path.exists(runner_bat):
            try:
                os.remove(runner_bat)
            except OSError:
                pass
        if temp_ctx is not None:
            temp_ctx.cleanup()


def _build_clean_child_env() -> dict[str, str]:
    """מסיר נתיבים זמניים של PyInstaller (_MEI) מהסביבה של samp.exe כדי למנוע נעילת תיקיית Temp."""
    env = os.environ.copy()
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        meipass_norm = os.path.normcase(os.path.abspath(meipass))
        path_parts = env.get("PATH", "").split(os.pathsep)
        env["PATH"] = os.pathsep.join(
            p for p in path_parts if os.path.normcase(os.path.abspath(p or ".")) != meipass_norm
        )
    for var in ("_MEIPASS2", "TCL_LIBRARY", "TK_LIBRARY"):
        env.pop(var, None)
    return env


def launch_game(
    install_dir: str,
    nickname: str,
    server_address: Optional[str] = None,
) -> subprocess.Popen:
    """מעדכן רג'יסטרי ומפעיל את SA-MP במצב מנותק מתהליך הלאנצ'ר."""
    samp_exe, gta_exe = get_exe_paths(install_dir)
    if not os.path.isfile(samp_exe) or not os.path.isfile(gta_exe):
        raise LauncherError("קבצי המשחק חסרים. לחץ על התקנה או תיקון קבצים.")

    cmd = [samp_exe]
    if server_address and server_address.strip():
        host, port = parse_server_address(server_address)
        formatted = f"{host}:{port}"
        save_server_address(formatted)
        save_launch_mode("direct")
        cmd.append(formatted)
    else:
        save_launch_mode("client")

    save_nickname(nickname)
    save_install_dir(install_dir)
    save_samp_gta_path(install_dir)

    if getattr(sys, "_MEIPASS", None):
        try:
            ctypes.windll.kernel32.SetDllDirectoryW(None)
        except Exception:
            pass

    creation_flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    return subprocess.Popen(
        cmd,
        cwd=install_dir,
        env=_build_clean_child_env(),
        close_fds=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creation_flags,
    )
