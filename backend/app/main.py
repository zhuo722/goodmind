from fastapi import FastAPI

from app.api.routes import router
from app.core.bootstrap import create_schema, seed_data, validate_for_startup
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.services.tool_queue import get_tool_queue_worker


def create_app() -> FastAPI:
    app = FastAPI(title="GoodMind Python", version="0.1.0")

    @app.on_event("startup")
    def startup() -> None:
        validate_for_startup(get_settings())
        create_schema()
        db = SessionLocal()
        try:
            seed_data(db)
        finally:
            db.close()
        worker = get_tool_queue_worker(get_settings())
        worker.start()
        app.state.tool_queue_worker = worker

    @app.on_event("shutdown")
    def shutdown() -> None:
        worker = getattr(app.state, "tool_queue_worker", None)
        if worker is not None:
            worker.stop()

    app.include_router(router)
    return app


app = create_app()
