"""Web adapter for the existing launcher worker; no private paths are served."""
from __future__ import annotations

import asyncio
import base64
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import signal
import shutil
import sys
import tempfile
import time
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parent.parent
WEB_FILES = Path(os.environ.get("LIFELOG_WEB_DIST", ROOT / "web" / "dist")).resolve()
SESSION_ROOT = Path(tempfile.mkdtemp(prefix="lifelogrpg-web-"))
MAX_BODY = 48 * 1024 * 1024
MAX_FILE = 10 * 1024 * 1024
MAX_UNPACKED = 32 * 1024 * 1024
TTL = 3600
MAX_SESSIONS = 24
ALLOWED_ACTIONS = {"download_pack", "delete_pack", "place_lookup", "local_places", "bike_plan",
                   "cross_search", "cross_bake", "preview", "search", "pin_map", "local_map", "cross_pin_map", "bake"}
SUFFIXES = (".osm.gz", ".scene-surfaces.json.gz", ".overture-buildings.json.gz", ".overture-ocean.json.gz",
            ".water-areas.json.gz", ".elevation.json.gz", ".focus.json")
IDENT = re.compile(r"pack-[0-9a-f]{14}\Z")
SESSIONS: dict[str, dict] = {}
CAPACITY = asyncio.Semaphore(1)
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def prevent_private_caching(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/health")
async def health():
    return {"ok": True}


def expire_sessions():
    now = time.monotonic()
    for token, state in list(SESSIONS.items()):
        if now - state["last"] > TTL and state.get("process") is None and not state["lock"].locked():
            shutil.rmtree(state["path"], ignore_errors=True)
            del SESSIONS[token]


def session(request: Request, response: JSONResponse | None = None):
    expire_sessions()
    token = request.cookies.get("lifelog_session", "")
    state = SESSIONS.get(token)
    if not state:
        if response is None:
            raise HTTPException(401, "会话已过期，请刷新后重试。")
        if len(SESSIONS) >= MAX_SESSIONS:
            idle = [(key, item) for key, item in SESSIONS.items()
                    if item.get("process") is None and not item["lock"].locked()]
            if not idle:
                raise HTTPException(503, "试玩人数较多，请稍后重试。")
            oldest, stale = min(idle, key=lambda pair: pair[1]["last"])
            shutil.rmtree(stale["path"], ignore_errors=True)
            del SESSIONS[oldest]
        token = secrets.token_urlsafe(32)
        path = SESSION_ROOT / secrets.token_hex(16)
        path.mkdir(mode=0o700)
        state = {"path": path, "last": time.monotonic(), "process": None, "lock": asyncio.Lock()}
        SESSIONS[token] = state
        secure = os.environ.get("LIFELOG_WEB_INSECURE_COOKIE") != "1"
        response.set_cookie("lifelog_session", token, max_age=TTL, httponly=True, secure=secure, samesite="strict", path="/")
    state["last"] = time.monotonic()
    return state


def check_origin(request: Request):
    origin = request.headers.get("origin")
    if not origin:
        raise HTTPException(403, "请求来源无效。")
    parsed = urlsplit(origin)
    if parsed.scheme not in ("https", "http") or parsed.netloc.lower() != request.headers.get("host", "").lower():
        raise HTTPException(403, "请求来源无效。")


async def body_json(request: Request):
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise HTTPException(415, "请求格式无效。")
    chunks, size = [], 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > MAX_BODY:
            raise HTTPException(413, "本机地图数据过大。")
        chunks.append(chunk)
    try:
        value = json.loads(b"".join(chunks))
    except (ValueError, UnicodeDecodeError):
        raise HTTPException(400, "请求格式无效。") from None
    if not isinstance(value, dict):
        raise HTTPException(400, "请求格式无效。")
    return value


def stop_worker(process):
    if process and process.returncode is None:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def install_client_maps(state: dict, value: dict):
    """Restore only validated bounded map files from this browser's local cache."""
    from baker.download_regions import LABEL, MAX_PACKS, validate_snapshot
    if not isinstance(value, dict):
        raise ValueError("地图缓存格式无效。")
    entries, files = value.get("entries", []), value.get("files", {})
    if not isinstance(entries, list) or len(entries) > MAX_PACKS or not isinstance(files, dict) or len(files) > MAX_PACKS * len(SUFFIXES):
        raise ValueError("地图缓存格式无效。")
    root = state["path"] / "map-packs"
    region_dir = root / "regions"
    region_dir.mkdir(parents=True, exist_ok=True)
    valid = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("地图缓存格式无效。")
        ident, name, bounds = entry.get("id"), entry.get("city"), entry.get("bbox")
        if not isinstance(ident, str) or not IDENT.fullmatch(ident) or not isinstance(name, str) or not LABEL.fullmatch(name):
            raise ValueError("地图缓存格式无效。")
        if not isinstance(bounds, list) or len(bounds) != 4 or any(type(n) not in (int, float) for n in bounds):
            raise ValueError("地图边界无效。")
        w, s, e, n = bounds
        if not 73 <= w < e <= 136 or not 17 <= s < n <= 55 or e-w > .08 or n-s > .05:
            raise ValueError("地图边界无效。")
        if ident != "pack-" + hashlib.sha256(json.dumps(tuple(bounds)).encode()).hexdigest()[:14]:
            raise ValueError("地图缓存与边界不一致。")
        if ident in valid or any(old["city"] == name for old in valid.values()):
            raise ValueError("地图缓存重复。")
        valid[ident] = entry
    decoded = {}
    for filename, encoded in files.items():
        if not isinstance(filename, str) or not isinstance(encoded, str) or len(encoded) > (MAX_FILE * 4 // 3 + 8):
            raise ValueError("地图文件过大。")
        ident = filename[:19]
        suffix = filename[19:]
        if ident not in valid or suffix not in SUFFIXES:
            raise ValueError("地图文件名无效。")
        try:
            raw = base64.b64decode(encoded, validate=True)
            if len(raw) > MAX_FILE:
                raise ValueError
            if suffix.endswith(".gz"):
                import io
                with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:
                    unpacked = f.read(MAX_UNPACKED + 1)
                if len(unpacked) > MAX_UNPACKED:
                    raise ValueError
                if suffix == ".osm.gz":
                    clean, _ = validate_snapshot(unpacked, tuple(valid[ident]["bbox"]))
                    raw = gzip.compress(clean, compresslevel=5, mtime=0)
                else:
                    json.loads(unpacked)
            else:
                json.loads(raw)
        except (ValueError, OSError, EOFError, UnicodeDecodeError):
            raise ValueError("地图缓存损坏，请重新下载。") from None
        decoded[filename] = raw
    for ident in valid:
        if ident + ".osm.gz" not in decoded and not (region_dir / (ident + ".osm.gz")).is_file():
            raise ValueError("地图缓存不完整，请重新下载。")
    for filename, raw in decoded.items():
        (region_dir / filename).write_bytes(raw)
    (root / "regions.json").write_text(json.dumps({"regions": list(valid.values())}, ensure_ascii=False), encoding="utf-8")
    return root


def collect_files(root: Path, recursive: bool = False):
    result, total = {}, 0
    paths = root.rglob("*") if recursive else root.glob("*")
    if not root.exists():
        return result
    for path in paths:
        if not path.is_file() or path.is_symlink():
            continue
        rel = path.relative_to(root).as_posix()
        if recursive:
            if not re.fullmatch(r"(?:[0-9]{1,2}/)*(?:iso(?:-ground|-front|-cover)?|travel|pin-map)\.(?:json|png)", rel):
                continue
        elif not (IDENT.fullmatch(rel[:19]) and rel[19:] in SUFFIXES):
            continue
        data = path.read_bytes()
        total += len(data)
        if len(data) > MAX_FILE or total > MAX_BODY // 2:
            raise ValueError("生成结果过大，请缩小地图范围。")
        result[rel] = base64.b64encode(data).decode("ascii")
    return result


@app.get("/api/session")
async def get_session(request: Request):
    response = JSONResponse({"ok": True})
    session(request, response)
    return response


@app.post("/api/run")
async def run_job(request: Request):
    check_origin(request)
    state = session(request)
    value = await body_json(request)
    payload = value.get("payload")
    if not isinstance(payload, dict) or payload.get("action") not in ALLOWED_ACTIONS:
        raise HTTPException(400, "不支持此操作。")
    if state["lock"].locked() or CAPACITY.locked():
        raise HTTPException(429, "当前有任务正在生成，请稍后重试。")
    async with state["lock"], CAPACITY:
        try:
            cache = await asyncio.to_thread(install_client_maps, state, value.get("maps", {}))
        except (TypeError, ValueError) as error:
            raise HTTPException(400, str(error)) from None
        job = state["path"] / secrets.token_hex(12)
        output = job / "output"
        output.mkdir(parents=True)
        payload = {**payload, "region_cache": str(cache), "output_dir": str(output)}
        (job / "request.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        process = await asyncio.create_subprocess_exec(sys.executable, "-m", "baker.launcher_worker", str(job / "request.json"),
                    cwd=ROOT, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
                    start_new_session=True)
        state["process"] = process
        try:
            await asyncio.wait_for(process.wait(), timeout=180)
        except asyncio.TimeoutError:
            stop_worker(process)
            await process.wait()
            raise HTTPException(504, "生成超时，请缩短路线后重试。") from None
        except asyncio.CancelledError:
            stop_worker(process)
            await process.wait()
            raise
        finally:
            state["process"] = None
        try:
            result = json.loads((job / "result.json").read_text(encoding="utf-8"))
            for key in ("log_path", "map_path"):
                if result.get(key):
                    result[key] = Path(result[key]).relative_to(output).as_posix()
            artifacts = await asyncio.to_thread(collect_files, output, True)
            registry = cache / "regions.json"
            catalog = json.loads(registry.read_text(encoding="utf-8")) if registry.is_file() else {"regions": []}
            maps = await asyncio.to_thread(collect_files, cache / "regions") if payload["action"] == "download_pack" else {}
            return {"result": result, "artifacts": artifacts, "catalog": catalog, "maps": maps}
        except (OSError, ValueError, KeyError):
            raise HTTPException(500, "无法读取生成结果。") from None
        finally:
            shutil.rmtree(job, ignore_errors=True)


@app.post("/api/cancel")
async def cancel(request: Request):
    check_origin(request)
    state = session(request)
    process = state.get("process")
    stop_worker(process)
    return {"ok": True}


if WEB_FILES.is_dir():
    app.mount("/", StaticFiles(directory=WEB_FILES, html=True), name="public")
