from contextlib import asynccontextmanager
import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from config import APP_NAME, APP_SLOGAN, APP_VERSION, BASE_DIR
from database.seed import seed_database
from routes.api_routes import router


@asynccontextmanager
async def lifespan(_: FastAPI):
    seed_database()
    yield


app = FastAPI(
    title=APP_NAME,
    description=f"{APP_NAME} — {APP_SLOGAN}",
    version=APP_VERSION,
    lifespan=lifespan,
)

app.include_router(router)
app.mount("/", StaticFiles(directory=str(BASE_DIR / "frontend"), html=True), name="frontend")


if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
