from fastapi import FastAPI
from app.modules.events.router import router as events_router
from app.modules.admins.router import router as admins_router


app = FastAPI()
app.include_router(events_router)
app.include_router(admins_router)


# events = [
#     {
#         "id": 1,
#         "name": "Nome do evento",
#         "venue": "Local do evento"
#     },
#     {
#         "id": 2,
#         "name": "Nome do",
#         "venue": "Local do"
#     },
#     {
#         "id": 3,
#         "name": "Nome",
#         "venue": "Local"
#     }
# ]


# @app.get("/")
# async def root():
#     return {"message": "Hello World!"}



# class EventCreate(BaseModel):
#     name: str
#     venue: str

# event = EventCreate(name="Evento", venue="Local")
# print(event)
# @app.get("/events")
# def get_events():
    
#     return events


# @app.post("/events")
# async def create_event(event: EventCreate):

#     new_event = {
#         "id": len(events) + 1,
#         **event.model_dump()
#     }

#     events.append(new_event)

# @app.get("/db_test")
# def test_db(db: Session = Depends(get_db)):
#     result = db.execute(
#         text("SELECT * FROM events")
#     )

#     events = result.mappings().all()

#     return [dict(event) for event in events]