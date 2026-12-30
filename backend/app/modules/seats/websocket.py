
import asyncio
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from redis.exceptions import RedisError

from app.core.redis import redis_client

router = APIRouter()
logger = logging.getLogger(__name__)


@router.websocket("/ws/events/{event_id}")
async def seat_updates(
    websocket: WebSocket,
    event_id: int
):
    channel = f"event:{event_id}:seats"

    pubsub = redis_client.pubsub()
    subscription_confirmed = asyncio.Event()
    websocket_accepted = asyncio.Event()
    client_disconnected = asyncio.Event()
    handshake_completed = False
    listener_task = None
    disconnect_task = None
    subscription_waiter = None
    handled_task_errors = set()

    def get_task_result(task):
        try:
            return task.result()
        except BaseException:
            handled_task_errors.add(task)
            raise

    async def close_if_connected(code):
        if not handshake_completed or client_disconnected.is_set():
            return

        try:
            await websocket.close(code=code)
        except WebSocketDisconnect:
            client_disconnected.set()
        except Exception:
            logger.warning(
                "Falha ao fechar WebSocket do evento %s",
                event_id,
                exc_info=True,
            )

    async def cleanup():
        tasks = [
            task
            for task in (listener_task, disconnect_task, subscription_waiter)
            if task is not None
        ]
        for task in tasks:
            if not task.done():
                task.cancel()

        try:
            results = await asyncio.gather(*tasks, return_exceptions=True)
            for task, result in zip(tasks, results):
                if (
                    isinstance(result, BaseException)
                    and not isinstance(result, asyncio.CancelledError)
                    and task not in handled_task_errors
                ):
                    logger.error(
                        "Falha numa tarefa WebSocket do evento %s",
                        event_id,
                        exc_info=(
                            type(result),
                            result,
                            result.__traceback__,
                        ),
                    )
        finally:
            try:
                await pubsub.unsubscribe(channel)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.warning(
                    "Falha ao remover subscrição Redis do evento %s",
                    event_id,
                    exc_info=True,
                )
            finally:
                try:
                    await pubsub.aclose()
                except asyncio.CancelledError:
                    raise
                except Exception:
                    logger.exception(
                        "Falha ao fechar Pub/Sub Redis do evento %s",
                        event_id,
                    )

    try:
        await pubsub.subscribe(channel)

        async def listen_for_updates():
            async for message in pubsub.listen():
                if (
                    message["type"] == "subscribe"
                    and message["channel"] == channel
                ):
                    subscription_confirmed.set()
                    await websocket_accepted.wait()
                    continue

                if message["type"] == "message":
                    await websocket_accepted.wait()
                    if client_disconnected.is_set():
                        return
                    await websocket.send_text(message["data"])

        async def wait_for_disconnect():
            while True:
                message = await websocket.receive()
                if message["type"] == "websocket.disconnect":
                    client_disconnected.set()
                    return

        listener_task = asyncio.create_task(listen_for_updates())
        subscription_waiter = asyncio.create_task(
            subscription_confirmed.wait()
        )

        done, _ = await asyncio.wait(
            (listener_task, subscription_waiter),
            return_when=asyncio.FIRST_COMPLETED
        )

        if listener_task in done:
            get_task_result(listener_task)
            raise RuntimeError(
                "Redis Pub/Sub terminou antes de confirmar a subscrição."
            )

        get_task_result(subscription_waiter)
        await websocket.accept()
        handshake_completed = True
        websocket_accepted.set()

        disconnect_task = asyncio.create_task(wait_for_disconnect())

        done, _ = await asyncio.wait(
            (listener_task, disconnect_task),
            return_when=asyncio.FIRST_COMPLETED
        )

        if disconnect_task in done:
            get_task_result(disconnect_task)
        if listener_task in done:
            get_task_result(listener_task)

    except WebSocketDisconnect:
        client_disconnected.set()
        logger.info("Cliente desconectado do evento %s", event_id)
    except RedisError as error:
        logger.warning(
            "Redis indisponível na ligação do evento %s: %s",
            event_id,
            error,
        )
        await close_if_connected(1013)
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.exception(
            "Erro inesperado na ligação WebSocket do evento %s",
            event_id,
        )
        await close_if_connected(1011)

    finally:
        cleanup_task = asyncio.create_task(cleanup())
        cancellation = None
        try:
            while not cleanup_task.done():
                try:
                    await asyncio.shield(cleanup_task)
                except asyncio.CancelledError as error:
                    if cleanup_task.cancelled():
                        raise
                    cancellation = error
            await asyncio.shield(cleanup_task)
        except asyncio.CancelledError:
            raise
        if cancellation is not None:
            raise cancellation
