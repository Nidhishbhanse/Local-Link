"""Local Link: a small, paired file-sharing server for a trusted LAN."""
import hashlib
import io
import ntpath
import os
import secrets
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path, PureWindowsPath

import qrcode
from qrcode.image.svg import SvgPathImage
from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware
from datetime import datetime, timezone
from threading import Lock

BASE_DIR = Path(__file__).resolve().parent
SHARED_DIR = BASE_DIR / "shared"
SHARED_DIR.mkdir(exist_ok=True)
INCOMING_DIR = SHARED_DIR / ".incoming"
INCOMING_DIR.mkdir(exist_ok=True)
MAX_UPLOAD = 100 * 1024 * 1024
LAN_IP = os.environ.get("LOCAL_LINK_IP", "127.0.0.1")
PORT = int(os.environ.get("LOCAL_LINK_PORT", "8000"))
LAN_URL = f"http://{LAN_IP}:{PORT}"
PAIR_CODE = secrets.token_hex(5).upper()
SESSIONS = {}
SESSION_LOCK = Lock()
COOKIE = "local_link_session"


@asynccontextmanager
async def lifespan(app: FastAPI):
    print(f"\nLocal Link: {LAN_URL}\nPairing code: {PAIR_CODE}\n", flush=True)
    yield


app = FastAPI(title="Local Link", version="0.2.0", lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", LAN_IP])


def paired(request: Request):
    token = request.cookies.get(COOKIE, "")

    with SESSION_LOCK:
        device = SESSIONS.get(token)

        if device is None:
            return False

        device["last_seen"] = datetime.now(
            timezone.utc
        ).isoformat()

        return True


def require_pairing(request: Request):
    if not paired(request):
        raise HTTPException(401, "Pair this device first")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    if request.method == "POST":
        origin = request.headers.get("origin")
        if origin and origin != f"http://{request.headers.get('host')}":
            return JSONResponse({"detail": "Cross-origin requests are blocked"}, status_code=403)
    if request.url.path == "/upload" and request.method == "POST":
        if not paired(request):
            return JSONResponse({"detail": "Pair this device first"}, status_code=401)
        try:
            length = int(request.headers.get("content-length", ""))
        except ValueError:
            return JSONResponse({"detail": "Content-Length is required"}, status_code=411)
        if length < 0 or length > MAX_UPLOAD + 1024 * 1024:
            return JSONResponse({"detail": "File is too large (100 MiB limit)"}, status_code=413)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    return response


class PairRequest(BaseModel):
    code: str
    device_name: str = "Unknown device"

@app.get("/")
def home():
    return FileResponse(BASE_DIR / "index.html", media_type="text/html")


@app.get("/health")
def health():
    return {"application": "Local Link", "status": "online", "version": "0.2.0"}


@app.get("/connection")
def connection():
    return {"url": LAN_URL}


@app.get("/qr")
def qr():
    data = io.BytesIO()
    qrcode.make(LAN_URL, image_factory=SvgPathImage, border=4).save(data)
    return Response(data.getvalue(), media_type="image/svg+xml")


@app.get("/session")
def session(request: Request):
    return {"paired": paired(request)}



@app.post("/pair")
def pair(body: PairRequest, request: Request):
    code = body.code.strip().upper()

    if not secrets.compare_digest(
        code.encode("utf-8"),
        PAIR_CODE.encode("utf-8")
    ):
        raise HTTPException(401, "Incorrect pairing code")

    token = secrets.token_urlsafe(32)
    device_id = secrets.token_hex(8)
    now = datetime.now(timezone.utc).isoformat()

    with SESSION_LOCK:
        old_token = request.cookies.get(COOKIE, "")
        SESSIONS.pop(old_token, None)

        SESSIONS[token] = {
            "id": device_id,
            "name": body.device_name.strip()[:80] or "Unknown device",
            "ip": request.client.host if request.client else "Unknown",
            "connected_at": now,
            "last_seen": now
        }

    response = JSONResponse({
        "paired": True,
        "device_id": device_id
    })

    response.set_cookie(
        COOKIE,
        token,
        httponly=True,
        samesite="strict"
    )

    return response


@app.post("/disconnect")
def disconnect(request: Request):
    token = request.cookies.get(COOKIE, "")

    with SESSION_LOCK:
        SESSIONS.pop(token, None)

    response = JSONResponse({"paired": False})
    response.delete_cookie(COOKIE)

    return response

def reserved_name(name: str):
    if hasattr(ntpath, "isreserved"):
        return ntpath.isreserved(name)
    return PureWindowsPath(name).is_reserved()


def validate_name(name: str):
    if (
        not name or len(name) > 200 or name in {".", ".."}
        or name.endswith((" ", "."))
        or any(c in '<>:"/\\|?*' or ord(c) < 32 for c in name)
        or Path(name).name != name
        or reserved_name(name)
    ):
        raise HTTPException(400, "Invalid filename")


def get_file(filename: str):
    validate_name(filename)
    file_path = SHARED_DIR / filename
    if (
        file_path.is_symlink()
        or file_path.resolve().parent != SHARED_DIR.resolve()
        or not file_path.is_file()
    ):
        raise HTTPException(404, "File not found")
    return file_path


@app.get("/files", dependencies=[Depends(require_pairing)])
def list_files():
    files = []
    for file in sorted(SHARED_DIR.iterdir(), key=lambda p: p.name.lower()):
        if file.is_symlink() or not file.is_file():
            continue
        try:
            validate_name(file.name)
            if file.resolve().parent != SHARED_DIR.resolve():
                continue
            size = file.stat().st_size
        except (OSError, HTTPException):
            continue
        files.append({"name": file.name, "extension": file.suffix, "size_bytes": size})
    return {"total_files": len(files), "files": files}


@app.get("/download/{filename}", dependencies=[Depends(require_pairing)])
def download_file(filename: str):
    file_path = get_file(filename)
    return FileResponse(file_path, filename=file_path.name, media_type="application/octet-stream")


@app.get("/checksum/{filename}", dependencies=[Depends(require_pairing)])
def checksum(filename: str):
    file_path = get_file(filename)
    with file_path.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    return {"name": filename, "sha256": digest}


@app.post("/upload", status_code=201, dependencies=[Depends(require_pairing)])
def upload_file(file: UploadFile = File(...)):
    filename = file.filename or ""
    validate_name(filename)
    target = SHARED_DIR / filename
    if target.exists() or target.is_symlink():
        raise HTTPException(409, "A file with that name already exists")
    temp_path = None
    size = 0
    try:
        with tempfile.NamedTemporaryFile(dir=INCOMING_DIR, delete=False) as output:
            temp_path = Path(output.name)
            while chunk := file.file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD:
                    raise HTTPException(413, "File is too large (100 MiB limit)")
                output.write(chunk)
        # Publish only a completed file, without overwriting an existing name.
        try:
            os.link(temp_path, target)
        except FileExistsError:
            raise HTTPException(409, "A file with that name already exists")
        return {"name": filename, "size_bytes": size}
    except OSError as exc:
        raise HTTPException(507, "Could not save file to shared storage") from exc
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
        file.file.close()


# File management
from threading import Lock

file_management_lock = Lock()


class RenameRequest(BaseModel):
    filename: str
    new_name: str


class DeleteRequest(BaseModel):
    filename: str


@app.post("/rename", dependencies=[Depends(require_pairing)])
def rename_file(body: RenameRequest):
    validate_name(body.new_name)

    with file_management_lock:
        source = get_file(body.filename)

        if source.name == body.new_name:
            return {"name": source.name}

        target = SHARED_DIR / body.new_name

        try:
            os.link(source, target)
        except FileExistsError:
            raise HTTPException(
                409, "A file with that name already exists"
            )
        except OSError as exc:
            raise HTTPException(409, "Could not rename file") from exc

        try:
            source.unlink()
        except OSError as exc:
            try:
                target.unlink()
            except OSError:
                raise HTTPException(
                    500, "Both names may remain; check shared folder"
                )
            raise HTTPException(409, "Could not rename file") from exc

        return {"name": body.new_name}


@app.post("/delete", dependencies=[Depends(require_pairing)])
def delete_file(body: DeleteRequest):
    with file_management_lock:
        source = get_file(body.filename)
        trash = SHARED_DIR / ".trash"

        try:
            trash.mkdir(exist_ok=True)

            if trash.is_symlink() or trash.resolve().parent != SHARED_DIR.resolve():
                raise OSError("Invalid trash directory")

            recovery = Path(tempfile.mkdtemp(dir=trash))
            source.rename(recovery / source.name)

        except OSError as exc:
            raise HTTPException(409, "Could not move file to trash") from exc

        return {
            "name": body.filename,
            "deleted": True
        }
