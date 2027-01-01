from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import config, db
from app.middleware.errorHandler import add_error_handlers
from app.middleware.uploadLimit import LimitUpload
from app.routers.runRouter import router
from app.services import directorService


@asynccontextmanager
async def lifespan(app: FastAPI):
    config.RUNS_DIR.mkdir(parents=True, exist_ok=True)
    await db.connect()
    await directorService.recover()
    yield
    await directorService.stop_all()
    await db.close()


app = FastAPI(lifespan=lifespan)
app.add_middleware(LimitUpload)
add_error_handlers(app)
app.include_router(router)
