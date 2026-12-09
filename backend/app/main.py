from fastapi import FastAPI

from app.modules.events.router import router as events_router
from app.modules.admins.router import router as admins_router
from app.modules.sectors.router import router as sectors_router
from app.modules.seats.router import router as seats_router
from app.modules.orders.router import router as orders_router

app = FastAPI()

app.include_router(events_router)
app.include_router(admins_router)
app.include_router(sectors_router)
app.include_router(seats_router)
app.include_router(orders_router)
