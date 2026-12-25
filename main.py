from fastapi import FastAPI

app = FastAPI()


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