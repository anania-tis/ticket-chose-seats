
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from redis.exceptions import RedisError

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

    try:
        await pubsub.subscribe(channel)

        async for message in pubsub.listen():

            if message["type"] == "message":

                await websocket.send_text(message["data"])

    except WebSocketDisconnect:
        print(f"Cliente desconectado do evento {event_id}")
    except RedisError as error:
        print(f"Redis indisponível na ligação do evento {event_id}: {error}")
        await websocket.close(code=1013)

    finally:
        try:
            await pubsub.unsubscribe(channel)
        except RedisError:
            pass
        await pubsub.aclose()
