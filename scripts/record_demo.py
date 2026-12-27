#!/usr/bin/env python3
"""Reproducible 60 fps virtual-clock demo capture pipeline for Muet Sans.

Serves the repository over an ephemeral localhost HTTP server, drives
``demo/index.html?record=1&aspect=<16x9|9x16>`` frame-by-frame via headless
Playwright, pipes raw PNG frames directly into ``ffmpeg`` (H.264 MP4), and
generates a labeled PNG contact sheet of key beats using Pillow.
"""

from __future__ import annotations

import argparse
import io
import json
import math
import mimetypes
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
from dataclasses import dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent

MIME_OVERRIDES: dict[str, str] = {
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".ttf": "font/ttf",
    ".otf": "font/otf",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".htm": "text/html; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}

ASPECT_DIMENSIONS: dict[str, tuple[int, int]] = {
    "16x9": (1920, 1080),
    "9x16": (1080, 1920),
}

DRAFT_DIMENSIONS: dict[str, tuple[int, int]] = {
    "16x9": (1280, 720),
    "9x16": (720, 1280),
}

RANGE_RE = re.compile(r"^bytes=(\d*)-(\d*)$")


class CaptureError(RuntimeError):
    """Raised when demo capture fails validation or runtime checks."""


@dataclass(frozen=True)
class Beat:
    """Single keyframe beat reported by ``window.__DEMO_BEATS``."""

    id: str
    time: float
    label: str


class LocalRepoHTTPServer:
    """Ephemeral localhost HTTP server supporting Range requests and no-store caching."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self.port: int = 0

    def start(self) -> int:
        root = self.root

        class RepoRequestHandler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                # Suppress routine access logs to keep progress output readable.
                return

            def do_HEAD(self) -> None:  # noqa: N802
                self._serve(send_body=False)

            def do_GET(self) -> None:  # noqa: N802
                self._serve(send_body=True)

            def _resolve_path(self) -> Path | None:
                parsed = urllib.parse.urlsplit(self.path)
                rel = urllib.parse.unquote(parsed.path).lstrip("/")
                if not rel:
                    rel = "index.html"
                candidate = (root / rel).resolve()
                try:
                    candidate.relative_to(root)
                except ValueError:
                    return None
                if candidate.is_dir():
                    candidate = candidate / "index.html"
                return candidate

            def _guess_mime(self, path: Path) -> str:
                ext = path.suffix.lower()
                if ext in MIME_OVERRIDES:
                    return MIME_OVERRIDES[ext]
                guessed, _ = mimetypes.guess_type(str(path))
                return guessed or "application/octet-stream"

            def _serve(self, *, send_body: bool) -> None:
                file_path = self._resolve_path()
                if file_path is None:
                    self._send_simple_error(HTTPStatus.FORBIDDEN, "Forbidden")
                    return
                if not file_path.is_file():
                    self._send_simple_error(HTTPStatus.NOT_FOUND, "Not Found")
                    return

                file_size = file_path.stat().st_size
                mime = self._guess_mime(file_path)
                range_header = self.headers.get("Range")

                start = 0
                end = file_size - 1
                status = HTTPStatus.OK

                if range_header:
                    parsed_range = _parse_byte_range(range_header, file_size)
                    if parsed_range is None:
                        self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                        self.send_header("Content-Range", f"bytes */{file_size}")
                        self.send_header("Cache-Control", "no-store")
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                        return
                    start, end = parsed_range
                    status = HTTPStatus.PARTIAL_CONTENT

                length = max(0, end - start + 1) if file_size > 0 else 0

                self.send_response(status)
                self.send_header("Content-Type", mime)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Cache-Control", "no-store")
                if status == HTTPStatus.PARTIAL_CONTENT:
                    self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
                self.send_header("Content-Length", str(length))
                self.end_headers()

                if not send_body or length == 0:
                    return

                try:
                    with file_path.open("rb") as fh:
                        fh.seek(start)
                        remaining = length
                        while remaining > 0:
                            chunk = fh.read(min(65536, remaining))
                            if not chunk:
                                break
                            self.wfile.write(chunk)
                            remaining -= len(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    return

            def _send_simple_error(self, status: HTTPStatus, message: str) -> None:
                body = f"{status.value} {message}\n".encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if self.command != "HEAD":
                    try:
                        self.wfile.write(body)
                    except (BrokenPipeError, ConnectionResetError):
                        return

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), RepoRequestHandler)
        self._httpd.daemon_threads = True
        self.port = int(self._httpd.server_address[1])
        self._thread = threading.Thread(
            target=self._httpd.serve_forever,
            name="muet-sans-demo-http",
            daemon=True,
        )
        self._thread.start()
        return self.port

    def stop(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
        if self._thread is not None:
            self._thread.join(timeout=3.0)
            self._thread = None


def _parse_byte_range(header: str, file_size: int) -> tuple[int, int] | None:
    """Parse a single HTTP ``Range: bytes=...`` header."""
    if file_size <= 0:
        return None
    match = RANGE_RE.match(header.strip())
    if not match:
        return None
    start_s, end_s = match.groups()
    if not start_s and not end_s:
        return None
    if start_s == "":
        suffix = int(end_s)
        if suffix <= 0:
            return None
        start = max(0, file_size - suffix)
        end = file_size - 1
    else:
        start = int(start_s)
        end = int(end_s) if end_s else file_size - 1
        if start >= file_size or end < start:
            return None
        end = min(end, file_size - 1)
    return start, end


def _parse_size(raw: str) -> tuple[int, int]:
    match = re.match(r"^(\d+)x(\d+)$", raw.strip().lower())
    if not match:
        raise argparse.ArgumentTypeError(
            f"Invalid --size {raw!r}; expected WIDTHxHEIGHT (e.g. 1920x1080)."
        )
    width, height = int(match.group(1)), int(match.group(2))
    if width <= 0 or height <= 0:
        raise argparse.ArgumentTypeError("--size dimensions must be positive.")
    if width % 2 != 0 or height % 2 != 0:
        raise argparse.ArgumentTypeError(
            f"--size {width}x{height} must use even dimensions for yuv420p H.264 encoding."
        )
    return width, height


def _check_dependencies(*, need_pillow: bool) -> tuple[Any, Any | None]:
    """Import Playwright and optionally Pillow with actionable errors."""
    missing: list[str] = []
    sync_playwright = None
    pil_modules = None

    try:
        from playwright.sync_api import sync_playwright as _sp  # type: ignore[import-not-found]

        sync_playwright = _sp
    except ImportError:
        missing.append("playwright")

    if need_pillow:
        try:
            from PIL import Image, ImageDraw, ImageFont  # type: ignore[import-not-found]

            pil_modules = (Image, ImageDraw, ImageFont)
        except ImportError:
            missing.append("Pillow")

    if missing:
        joined = ", ".join(missing)
        raise CaptureError(
            f"Missing Python dependency ({joined}). "
            f"Install optional demo requirements with:\n"
            f"  {sys.executable} -m pip install -r {REPO_ROOT / 'requirements-demo.txt'}"
        )
    return sync_playwright, pil_modules


def _find_ffmpeg() -> tuple[str, str | None]:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise CaptureError(
            "ffmpeg was not found on PATH. Install it first (e.g. `brew install ffmpeg`)."
        )
    return ffmpeg_bin, shutil.which("ffprobe")


def _extract_revision(name: str) -> int:
    match = re.search(r"(\d+)$", name)
    return int(match.group(1)) if match else -1


def _discover_cached_chromium() -> Path | None:
    """Locate the newest cached Playwright Chromium or headless shell executable."""
    cache_roots: list[Path] = []
    env_browsers = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if env_browsers and env_browsers != "0":
        cache_roots.append(Path(env_browsers).expanduser())
    cache_roots.append(Path.home() / "Library" / "Caches" / "ms-playwright")
    cache_roots.append(Path.home() / ".cache" / "ms-playwright")

    machine = platform.machine().lower()
    sys_name = platform.system().lower()
    prefer_arm64 = machine in ("arm64", "aarch64")

    candidates: list[tuple[int, int, int, Path]] = []

    for root in cache_roots:
        if not root.is_dir():
            continue
        for entry in root.iterdir():
            if not entry.is_dir():
                continue
            name = entry.name
            if name.startswith("chromium_headless_shell-"):
                kind_priority = 1
                rel_paths = [
                    "chrome-headless-shell-mac-arm64/chrome-headless-shell",
                    "chrome-headless-shell-mac-x64/chrome-headless-shell",
                    "chrome-linux/headless_shell",
                    "chrome-headless-shell-linux64/chrome-headless-shell",
                ]
            elif name.startswith("chromium-"):
                kind_priority = 2
                rel_paths = [
                    "chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing",
                    "chrome-mac-x64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing",
                    "chrome-mac/Chromium.app/Contents/MacOS/Chromium",
                    "chrome-linux/chrome",
                ]
            else:
                continue

            rev = _extract_revision(name)
            for rel in rel_paths:
                exe = entry / rel
                if not (exe.is_file() and os.access(exe, os.X_OK)):
                    continue
                arch_score = 0
                if sys_name == "darwin":
                    if prefer_arm64 and "arm64" in rel:
                        arch_score = 2
                    elif not prefer_arm64 and ("x64" in rel or "chrome-mac/" in rel):
                        arch_score = 2
                    elif "mac" in rel:
                        arch_score = 1
                elif "linux" in rel:
                    arch_score = 2
                candidates.append((arch_score, rev, kind_priority, exe))

    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
    return candidates[0][3]


def _resolve_chromium_executable(browser_type: Any) -> str | None:
    """Return an explicit Chromium path if needed, or None to use Playwright's default."""
    env_path = os.environ.get("CHROME_PATH")
    if env_path:
        path = Path(env_path).expanduser()
        if not path.is_file():
            raise CaptureError(f"CHROME_PATH does not exist: {path}")
        return str(path)

    default_exe = getattr(browser_type, "executable_path", None)
    if default_exe and Path(default_exe).is_file():
        return None

    cached = _discover_cached_chromium()
    if cached is not None:
        return str(cached)

    return None


def _launch_browser(playwright: Any, browser_name: str) -> Any:
    if browser_name == "webkit":
        return playwright.webkit.launch(headless=True)

    browser_type = playwright.chromium
    executable_path = _resolve_chromium_executable(browser_type)

    base_args = ["--font-render-hinting=none"]
    launch_kwargs: dict[str, Any] = {"headless": True}
    if executable_path:
        launch_kwargs["executable_path"] = executable_path
        print(f"[browser] Using Chromium executable: {executable_path}")

    if platform.system() == "Darwin":
        metal_args = ["--use-angle=metal", *base_args]
        try:
            return browser_type.launch(args=metal_args, **launch_kwargs)
        except Exception as exc:  # noqa: BLE001
            print(
                f"[browser] Metal launch failed ({exc}); retrying with default headless args.",
                file=sys.stderr,
            )

    try:
        return browser_type.launch(args=base_args, **launch_kwargs)
    except Exception as exc:  # noqa: BLE001
        raise CaptureError(
            f"Failed to launch Playwright {browser_name}: {exc}\n"
            f"Tip: set CHROME_PATH or run `playwright install {browser_name}`."
        ) from exc


def _output_video_path(output_dir: Path, aspect: str, *, draft: bool) -> Path:
    if aspect == "16x9":
        stem = "muet-sans-demo-1080p-draft" if draft else "muet-sans-demo-1080p"
    else:
        stem = "muet-sans-demo-vertical-draft" if draft else "muet-sans-demo-vertical"
    return output_dir / f"{stem}.mp4"


def _format_duration(seconds: float) -> str:
    seconds = max(0.0, seconds)
    mins, secs = divmod(int(round(seconds)), 60)
    if mins > 0:
        return f"{mins}m{secs:02d}s"
    return f"{secs}s"


def _format_size(num_bytes: int) -> str:
    if num_bytes >= 1024 * 1024:
        return f"{num_bytes / (1024 * 1024):.2f} MB"
    return f"{num_bytes / 1024:.1f} KB"


def _probe_video(ffprobe_bin: str | None, video_path: Path) -> str | None:
    if not ffprobe_bin:
        return None
    cmd = [
        ffprobe_bin,
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=codec_name,profile,width,height,r_frame_rate,pix_fmt,nb_frames",
        "-show_entries",
        "format=duration,bit_rate",
        "-of",
        "json",
        str(video_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        return None
    try:
        data = json.loads(proc.stdout)
        stream = (data.get("streams") or [{}])[0]
        fmt = data.get("format") or {}
        codec = stream.get("codec_name", "?")
        profile = stream.get("profile", "?")
        w = stream.get("width", "?")
        h = stream.get("height", "?")
        pix_fmt = stream.get("pix_fmt", "?")
        rate = stream.get("r_frame_rate", "?")
        dur = float(fmt.get("duration", 0.0))
        bitrate = int(fmt.get("bit_rate", 0))
        kbps = f"{bitrate // 1000} kbps" if bitrate else "? kbps"
        return f"{codec} ({profile}), {w}x{h}, {pix_fmt}, {rate} fps, {dur:.2f}s, {kbps}"
    except (ValueError, KeyError, TypeError):
        return None


def _load_pil_font(image_font_mod: Any, size: int) -> Any:
    font_candidates = [
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/SFNS.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/TTF/DejaVuSans.ttf",
    ]
    for path in font_candidates:
        if Path(path).is_file():
            try:
                return image_font_mod.truetype(path, size=size)
            except OSError:
                continue
    return image_font_mod.load_default()


def _truncate_text(draw: Any, text: str, font: Any, max_width: int) -> str:
    if draw.textlength(text, font=font) <= max_width:
        return text
    ellipsis = "..."
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if draw.textlength(text[:mid] + ellipsis, font=font) <= max_width:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo].rstrip() + ellipsis


def _build_contact_sheet(
    pil_modules: tuple[Any, Any, Any],
    stills: list[tuple[Beat, bytes]],
    *,
    aspect: str,
    width: int,
    height: int,
    fps: int,
    out_path: Path,
) -> None:
    Image, ImageDraw, ImageFont = pil_modules
    if not stills:
        return

    cols = 3 if aspect == "16x9" else 4
    cols = min(cols, len(stills))
    rows = math.ceil(len(stills) / cols)

    thumb_w = 560 if aspect == "16x9" else 340
    thumb_h = max(1, int(round(thumb_w * (height / width))))

    outer_pad = 28
    gutter = 20
    header_h = 56
    caption_h = 40

    sheet_w = outer_pad * 2 + cols * thumb_w + (cols - 1) * gutter
    sheet_h = outer_pad * 2 + header_h + rows * (thumb_h + caption_h) + (rows - 1) * gutter

    bg_color = (17, 18, 22)
    card_bg = (26, 28, 34)
    border_color = (50, 54, 64)
    title_color = (242, 243, 247)
    meta_color = (158, 164, 178)
    time_color = (130, 180, 255)

    sheet = Image.new("RGB", (sheet_w, sheet_h), bg_color)
    draw = ImageDraw.Draw(sheet)

    title_font = _load_pil_font(ImageFont, 22)
    label_font = _load_pil_font(ImageFont, 15)
    time_font = _load_pil_font(ImageFont, 14)

    header_text = f"Muet Sans Demo Contact Sheet  |  {aspect}  ({width}x{height} @ {fps} fps)"
    draw.text((outer_pad, outer_pad + 10), header_text, fill=title_color, font=title_font)

    resampling = getattr(Image, "Resampling", Image).LANCZOS

    for idx, (beat, png_bytes) in enumerate(stills):
        row = idx // cols
        col = idx % cols
        x0 = outer_pad + col * (thumb_w + gutter)
        y0 = outer_pad + header_h + row * (thumb_h + caption_h + gutter)

        # Card container
        draw.rectangle(
            [x0 - 1, y0 - 1, x0 + thumb_w, y0 + thumb_h + caption_h],
            fill=card_bg,
            outline=border_color,
            width=1,
        )

        with Image.open(io.BytesIO(png_bytes)) as img:
            thumb = img.convert("RGB").resize((thumb_w, thumb_h), resampling)
            sheet.paste(thumb, (x0, y0))

        # Beat caption bar
        ts_text = f"{idx + 1:02d}  {beat.time:05.2f}s"
        ts_x = x0 + 12
        text_y = y0 + thumb_h + 11
        draw.text((ts_x, text_y), ts_text, fill=time_color, font=time_font)

        ts_w = int(math.ceil(draw.textlength(ts_text, font=time_font)))
        label_x = ts_x + ts_w + 14
        max_label_w = max(40, (x0 + thumb_w - 12) - label_x)
        label_str = _truncate_text(draw, beat.label or beat.id, label_font, max_label_w)
        draw.text((label_x, text_y), label_str, fill=meta_color, font=label_font)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG", optimize=True)


def _step_frame(page: Any, t: float) -> bytes:
    page.evaluate(
        """async (t) => {
            window.__recordFrame(t);
            await new Promise((resolve) =>
                requestAnimationFrame(() => requestAnimationFrame(resolve))
            );
        }""",
        t,
    )
    return page.screenshot(type="png")


def _extract_beats(page: Any, duration: float) -> list[Beat]:
    raw_beats = page.evaluate("() => window.__DEMO_BEATS || null")
    beats: list[Beat] = []
    if isinstance(raw_beats, list):
        for idx, item in enumerate(raw_beats):
            if not isinstance(item, dict):
                continue
            try:
                t = float(item["time"])
            except (KeyError, TypeError, ValueError):
                continue
            t = max(0.0, min(duration, t))
            beat_id = str(item.get("id") or f"beat-{idx + 1}")
            label = str(item.get("label") or beat_id)
            beats.append(Beat(id=beat_id, time=t, label=label))

    if not beats:
        print(
            "[contact-sheet] window.__DEMO_BEATS was empty; using 6 evenly spaced fallback beats.",
            file=sys.stderr,
        )
        steps = 6
        for i in range(steps):
            t = duration * (i / (steps - 1)) if steps > 1 else 0.0
            beats.append(Beat(id=f"frame-{i + 1}", time=t, label=f"t={t:.2f}s"))
    return beats


def _assert_no_page_errors(errors: list[str], stage: str) -> None:
    if errors:
        joined = "\n  - ".join(errors)
        raise CaptureError(f"Page/network error(s) detected during {stage}:\n  - {joined}")


def _capture_aspect(
    *,
    browser: Any,
    port: int,
    aspect: str,
    width: int,
    height: int,
    dpr: float,
    fps: int,
    seconds_override: float | None,
    crf: int,
    draft: bool,
    contact_sheet: bool,
    ready_timeout: float,
    output_dir: Path,
    ffmpeg_bin: str,
    ffprobe_bin: str | None,
    pil_modules: tuple[Any, Any, Any] | None,
) -> Path:
    url = f"http://127.0.0.1:{port}/demo/index.html?record=1&aspect={aspect}"
    out_video = _output_video_path(output_dir, aspect, draft=draft)
    out_video.parent.mkdir(parents=True, exist_ok=True)

    errors: list[str] = []
    context = None
    page = None
    ffmpeg_proc: subprocess.Popen[bytes] | None = None
    stderr_lines: list[str] = []
    stderr_thread: threading.Thread | None = None

    try:
        context = browser.new_context(
            viewport={"width": width, "height": height},
            device_scale_factor=dpr,
        )
        page = context.new_page()

        def on_console(msg: Any) -> None:
            if msg.type == "error":
                errors.append(f"console.error: {msg.text}")

        def on_pageerror(exc: Any) -> None:
            errors.append(f"pageerror: {exc}")

        def on_response(resp: Any) -> None:
            if resp.status >= 400:
                if resp.status == 404 and urllib.parse.urlsplit(resp.url).path == "/favicon.ico":
                    return
                errors.append(f"HTTP {resp.status} for {resp.url}")

        def on_requestfailed(req: Any) -> None:
            failure = getattr(req, "failure", None)
            errors.append(f"requestfailed ({failure}) for {req.url}")

        page.on("console", on_console)
        page.on("pageerror", on_pageerror)
        page.on("response", on_response)
        page.on("requestfailed", on_requestfailed)

        print(f"\n[{aspect}] Loading {url} ({width}x{height}, dpr={dpr})")
        response = page.goto(url, wait_until="domcontentloaded", timeout=int(ready_timeout * 1000))
        if response is None or response.status >= 400:
            status = response.status if response else "no response"
            raise CaptureError(f"Failed to load {url} (HTTP {status}).")

        # Poll window.__ready with fail-fast error checking.
        deadline = time.monotonic() + ready_timeout
        while True:
            _assert_no_page_errors(errors, "page initialization")
            is_ready = bool(page.evaluate("() => Boolean(window.__ready)"))
            if is_ready:
                break
            if time.monotonic() >= deadline:
                raise CaptureError(
                    f"Timed out after {ready_timeout:.1f}s waiting for window.__ready === true on {url}."
                )
            time.sleep(0.05)

        has_record_fn = bool(page.evaluate("() => typeof window.__recordFrame === 'function'"))
        if not has_record_fn:
            raise CaptureError("window.__recordFrame(t) is not defined on the demo page.")

        if seconds_override is not None:
            duration = seconds_override
        else:
            raw_duration = page.evaluate("() => window.__DEMO_DURATION")
            try:
                duration = float(raw_duration)
            except (TypeError, ValueError) as exc:
                raise CaptureError(
                    f"window.__DEMO_DURATION must be a positive number, got {raw_duration!r}."
                ) from exc

        if not math.isfinite(duration) or duration <= 0:
            raise CaptureError(f"Demo duration must be a positive finite number, got {duration!r}.")

        # Generate contact sheet before main capture so reviewers get exact beat stills.
        if contact_sheet and pil_modules is not None:
            beats = _extract_beats(page, duration)
            stills: list[tuple[Beat, bytes]] = []
            for beat in beats:
                png_bytes = _step_frame(page, beat.time)
                _assert_no_page_errors(errors, f"contact-sheet beat {beat.id!r} (t={beat.time:.2f}s)")
                stills.append((beat, png_bytes))
            sheet_path = output_dir / f"contact-sheet-{aspect}.png"
            _build_contact_sheet(
                pil_modules,
                stills,
                aspect=aspect,
                width=width,
                height=height,
                fps=fps,
                out_path=sheet_path,
            )
            print(
                f"[{aspect}] Wrote contact sheet: {sheet_path} "
                f"({len(stills)} beats, {_format_size(sheet_path.stat().st_size)})"
            )

        total_frames = int(round(duration * fps)) + 1
        ffmpeg_cmd = [
            ffmpeg_bin,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "image2pipe",
            "-vcodec",
            "png",
            "-r",
            str(fps),
            "-i",
            "-",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-crf",
            str(crf),
            "-preset",
            "slow",
            "-profile:v",
            "high",
            "-level",
            "4.2",
            "-movflags",
            "+faststart",
            "-colorspace",
            "bt709",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-an",
            str(out_video),
        ]

        ffmpeg_proc = subprocess.Popen(
            ffmpeg_cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )

        def _drain_stderr() -> None:
            assert ffmpeg_proc is not None and ffmpeg_proc.stderr is not None
            for line in ffmpeg_proc.stderr:
                stderr_lines.append(line.decode("utf-8", errors="replace").rstrip())

        stderr_thread = threading.Thread(target=_drain_stderr, daemon=True)
        stderr_thread.start()

        assert ffmpeg_proc.stdin is not None
        start_wall = time.monotonic()
        last_report = 0.0
        report_every = max(1, fps // 2)

        print(
            f"[{aspect}] Capturing {total_frames} frames "
            f"({duration:.2f}s @ {fps} fps, crf={crf}) -> {out_video}"
        )

        for i in range(total_frames):
            t = min(duration, i / fps)
            png_bytes = _step_frame(page, t)
            _assert_no_page_errors(errors, f"frame {i + 1}/{total_frames} (t={t:.3f}s)")

            try:
                ffmpeg_proc.stdin.write(png_bytes)
            except BrokenPipeError as exc:
                stderr_msg = "\n".join(stderr_lines).strip()
                raise CaptureError(
                    f"ffmpeg pipe closed early at frame {i + 1}/{total_frames}."
                    + (f"\nffmpeg stderr:\n{stderr_msg}" if stderr_msg else "")
                ) from exc

            now = time.monotonic()
            if i == 0 or (i + 1) == total_frames or (i + 1) % report_every == 0 or (now - last_report) >= 2.0:
                elapsed = now - start_wall
                done = i + 1
                rate = done / elapsed if elapsed > 0 else 0.0
                eta = (total_frames - done) / rate if rate > 0 else 0.0
                pct = (done / total_frames) * 100.0
                print(
                    f"  [{aspect}] {done:>4}/{total_frames} ({pct:5.1f}%) "
                    f"t={t:5.2f}s | elapsed {_format_duration(elapsed)} | ETA {_format_duration(eta)}",
                    flush=True,
                )
                last_report = now

        ffmpeg_proc.stdin.close()
        ffmpeg_proc.stdin = None
        return_code = ffmpeg_proc.wait()
        if stderr_thread is not None:
            stderr_thread.join(timeout=3.0)

        if return_code != 0:
            stderr_msg = "\n".join(stderr_lines).strip()
            raise CaptureError(
                f"ffmpeg exited with status {return_code}."
                + (f"\nffmpeg stderr:\n{stderr_msg}" if stderr_msg else "")
            )

        total_elapsed = time.monotonic() - start_wall
        file_size = out_video.stat().st_size
        print(
            f"[{aspect}] Done in {_format_duration(total_elapsed)}: "
            f"{out_video} ({_format_size(file_size)})"
        )
        probe_summary = _probe_video(ffprobe_bin, out_video)
        if probe_summary:
            print(f"[{aspect}] ffprobe: {probe_summary}")

        return out_video
    finally:
        if ffmpeg_proc is not None:
            if ffmpeg_proc.stdin is not None:
                try:
                    ffmpeg_proc.stdin.close()
                except OSError:
                    pass
            if ffmpeg_proc.poll() is None:
                ffmpeg_proc.terminate()
                try:
                    ffmpeg_proc.wait(timeout=5.0)
                except subprocess.TimeoutExpired:
                    ffmpeg_proc.kill()
                    ffmpeg_proc.wait(timeout=3.0)
        if stderr_thread is not None and stderr_thread.is_alive():
            stderr_thread.join(timeout=1.0)
        if page is not None:
            try:
                page.close()
            except Exception:  # noqa: BLE001
                pass
        if context is not None:
            try:
                context.close()
            except Exception:  # noqa: BLE001
                pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Capture demo/index.html on a deterministic virtual clock and encode "
            "60 fps H.264 MP4 deliverables via ffmpeg."
        )
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("demo/out"),
        help="Output directory for MP4 videos and contact sheets (default: demo/out).",
    )
    parser.add_argument(
        "--aspect",
        choices=("16x9", "9x16", "both"),
        default="16x9",
        help="Aspect ratio preset to record (default: 16x9).",
    )
    parser.add_argument(
        "--fps",
        type=int,
        default=None,
        help="Capture frame rate (default: 60, or 15 when --draft is set).",
    )
    parser.add_argument(
        "--seconds",
        type=float,
        default=None,
        help="Optional duration override in seconds (default: window.__DEMO_DURATION).",
    )
    parser.add_argument(
        "--crf",
        type=int,
        default=16,
        help="H.264 CRF quality factor, lower is higher quality (default: 16).",
    )
    parser.add_argument(
        "--contact-sheet",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Generate a labeled PNG contact sheet of window.__DEMO_BEATS (default: enabled).",
    )
    parser.add_argument(
        "--draft",
        action="store_true",
        help="Fast draft preview: 15 fps (unless --fps is set) at 1280x720 / 720x1280.",
    )
    parser.add_argument(
        "--browser",
        choices=("chromium", "webkit"),
        default="chromium",
        help="Playwright browser engine (default: chromium).",
    )
    parser.add_argument(
        "--size",
        type=_parse_size,
        default=None,
        help="Optional viewport size override as WIDTHxHEIGHT (must be even integers).",
    )
    parser.add_argument(
        "--dpr",
        type=float,
        default=1.0,
        help="Device scale factor override (default: 1.0).",
    )
    parser.add_argument(
        "--ready-timeout",
        type=float,
        default=15.0,
        help="Seconds to wait for window.__ready === true (default: 15.0).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    fps = args.fps if args.fps is not None else (15 if args.draft else 60)
    if fps <= 0:
        parser.error("--fps must be a positive integer.")
    if args.seconds is not None and (not math.isfinite(args.seconds) or args.seconds <= 0):
        parser.error("--seconds must be a positive finite number.")
    if args.dpr <= 0:
        parser.error("--dpr must be positive.")
    if not (0 <= args.crf <= 51):
        parser.error("--crf must be between 0 and 51.")
    if args.ready_timeout <= 0:
        parser.error("--ready-timeout must be positive.")

    aspects = ["16x9", "9x16"] if args.aspect == "both" else [args.aspect]
    output_dir = args.output_dir if args.output_dir.is_absolute() else (REPO_ROOT / args.output_dir)

    demo_entry = REPO_ROOT / "demo" / "index.html"
    if not demo_entry.is_file():
        print(
            f"Error: Demo entrypoint not found: {demo_entry}",
            file=sys.stderr,
        )
        return 1

    try:
        ffmpeg_bin, ffprobe_bin = _find_ffmpeg()
        sync_playwright, pil_modules = _check_dependencies(need_pillow=args.contact_sheet)
    except CaptureError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    server = LocalRepoHTTPServer(REPO_ROOT)
    playwright_cm = None
    browser = None

    try:
        port = server.start()
        print(f"[server] Serving {REPO_ROOT} at http://127.0.0.1:{port}/")

        playwright_cm = sync_playwright()
        playwright = playwright_cm.start()
        browser = _launch_browser(playwright, args.browser)

        for aspect in aspects:
            if args.size is not None:
                width, height = args.size
            elif args.draft:
                width, height = DRAFT_DIMENSIONS[aspect]
            else:
                width, height = ASPECT_DIMENSIONS[aspect]

            pixel_w = int(round(width * args.dpr))
            pixel_h = int(round(height * args.dpr))
            if pixel_w % 2 != 0 or pixel_h % 2 != 0:
                raise CaptureError(
                    f"Effective pixel dimensions {pixel_w}x{pixel_h} "
                    f"({width}x{height} @ dpr={args.dpr}) must be even for yuv420p H.264."
                )

            _capture_aspect(
                browser=browser,
                port=port,
                aspect=aspect,
                width=width,
                height=height,
                dpr=args.dpr,
                fps=fps,
                seconds_override=args.seconds,
                crf=args.crf,
                draft=args.draft,
                contact_sheet=args.contact_sheet,
                ready_timeout=args.ready_timeout,
                output_dir=output_dir,
                ffmpeg_bin=ffmpeg_bin,
                ffprobe_bin=ffprobe_bin,
                pil_modules=pil_modules,
            )

        return 0
    except KeyboardInterrupt:
        print("\nInterrupted; cleaning up subprocesses and server.", file=sys.stderr)
        return 130
    except CaptureError as exc:
        print(f"\nError: {exc}", file=sys.stderr)
        return 1
    finally:
        if browser is not None:
            try:
                browser.close()
            except Exception:  # noqa: BLE001
                pass
        if playwright_cm is not None:
            try:
                playwright_cm.stop()
            except Exception:  # noqa: BLE001
                pass
        server.stop()


if __name__ == "__main__":
    raise SystemExit(main())
