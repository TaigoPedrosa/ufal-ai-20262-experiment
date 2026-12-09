from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from dishka import make_async_container
from dishka.integrations.fastapi import setup_dishka
from fastapi import FastAPI

from tutor_ai.config.di import AppProvider
from tutor_ai.routers.api import router


def create_app() -> FastAPI:
    container = make_async_container(AppProvider())

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await container.close()

    app = FastAPI(title="Tutor multiagente", lifespan=lifespan)
    app.include_router(router)
    setup_dishka(container, app)
    return app


app = create_app()
