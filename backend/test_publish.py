
import asyncio

from app.core.redis import redis_client


async def main():
    mensagem = "TESTE: Lugar A5 foi actualizado!"

    await redis_client.publish(
        "event:10:seats",
        mensagem
    )

    print(f"Mensagem publicada: {mensagem}")

    await redis_client.aclose()


asyncio.run(main())
