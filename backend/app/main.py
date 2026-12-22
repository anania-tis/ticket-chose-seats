
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.exceptions import RedisError

from app.core.redis import redis_client
from app.database.connection import SessionLocal, engine
from app.modules.templates.bootstrap import ensure_visual_layer

from app.modules.events.router import router as events_router
from app.modules.admins.router import router as admins_router
from app.modules.sectors.router import router as sectors_router
from app.modules.seats.router import router as seats_router
from app.modules.orders.router import router as orders_router
from app.modules.statistics.router import router as statistics_router
from app.modules.tickets.router import router as tickets_router
from app.modules.seats.websocket import router as websocket_router
from app.modules.templates.router import router as templates_router


logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        await redis_client.ping()
        logger.info("Redis conectado com sucesso.")

    except RedisError:
        logger.warning(
            "Redis indisponível. A API continuará a funcionar sem Redis."
        )

    db = SessionLocal()
    try:
        ensure_visual_layer(engine, db)
    finally:
        db.close()

    yield

    await redis_client.aclose()


app = FastAPI(lifespan=lifespan)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5500",
        "http://127.0.0.1:5500",
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(events_router)
app.include_router(admins_router)
app.include_router(sectors_router)
app.include_router(seats_router)
app.include_router(orders_router)
app.include_router(statistics_router)
app.include_router(tickets_router)
app.include_router(websocket_router)
app.include_router(templates_router)
