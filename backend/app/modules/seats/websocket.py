
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.redis import redis_client

router = APIRouter()


@router.websocket("/ws/events/{event_id}")
async def seat_updates(
    websocket: WebSocket,
    event_id: int
):
    await websocket.accept()

    channel = f"event:{event_id}:seats"

    pubsub = redis_client.pubsub()

    await pubsub.subscribe(channel)

    try:
        async for message in pubsub.listen():

            if message["type"] == "message":

                await websocket.send_text(message["data"])

    except WebSocketDisconnect:
        print(f"Cliente desconectado do evento {event_id}")

    finally:
        await pubsub.unsubscribe(channel)
        await pubsub.aclose()
