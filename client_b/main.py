from pathlib import Path
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
import uvicorn

BASE = Path(__file__).parent / "static"
app = FastAPI()
app.mount("/", StaticFiles(directory=str(BASE), html=True), name="static")

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=3002)