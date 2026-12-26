from fastapi import FastAPI
from fastapi.responses import FileResponse
from pathlib import Path

app = FastAPI()

BASE_DIR = Path(__file__).resolve().parent
SHARED_DIR = BASE_DIR / "shared"

SHARED_DIR.mkdir(exist_ok=True)


@app.get("/")
def home():
    return {"message": "Local Link is running"}


@app.get("/health")
def health():
    return {
        "application": "Local Link",
        "status": "online",
        "version": "0.1.0"
    }

@app.get("/files")
def list_files():
    files = []

    for file in SHARED_DIR.iterdir():
        if file.is_file() and not file.is_symlink():
            files.append({
                "name": file.name,
                "extension": file.suffix,
                "size_bytes": file.stat().st_size
            })

    return {
        "total_files": len(files),
        "files": files
    }

@app.get("/download/{filename}")
def download_file(filename: str):
    file_path = SHARED_DIR / filename

    if (
        file_path.is_symlink()
        or file_path.resolve().parent != SHARED_DIR.resolve()
        or not file_path.is_file()
    ):
        raise HTTPException(
            status_code=404,
            detail="File not found"
        )

    return FileResponse(
        path=file_path,
        filename=file_path.name,
        media_type="application/octet-stream"
    )