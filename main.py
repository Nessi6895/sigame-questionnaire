from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager

from app.routes import packages
from app.fs import ensure_storage_root

@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_storage_root()
    yield


app = FastAPI(title="SIGame Pack Editor", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="app/static"), name="static")

app.include_router(packages.router)







@app.get("/")
def root():
    return RedirectResponse(url="/packages", status_code=303)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
