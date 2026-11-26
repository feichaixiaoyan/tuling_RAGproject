"""微信客服应用入口，负责初始化服务和注册回调路由。"""

from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI

from mildoc_chat.routers.wecom_callback_routers import router as callback_router
from mildoc_chat.services.wecom_callback_service import create_callback_crypto
from mildoc_chat.services.kf_message_handler import create_message_worker


def create_app(message_worker_factory=None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
        app.state.callback_crypto = create_callback_crypto()
        app.state.message_worker = (message_worker_factory or create_message_worker)()
        app.state.message_worker.start()
        try:
            yield
        finally:
            app.state.message_worker.stop()

    application = FastAPI(title="Mildoc 微信客服", lifespan=lifespan)
    application.include_router(callback_router)

    @application.get("/health")
    def health_check() -> dict[str, str]:
        return {"status": "OK", "service": "mildoc_chat"}

    return application


app = create_app()
