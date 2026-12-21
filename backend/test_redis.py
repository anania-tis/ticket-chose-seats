
import asyncio

from app.core.redis import redis_client


async def main():

    await redis_client.set("teste", "Redis conectado!")

    resultado = await redis_client.get("teste")

    print(resultado)

    await redis_client.aclose()


asyncio.run(main())
