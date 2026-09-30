from datetime import timedelta

from lumen.core.ratelimit import open_redis


async def test_connects_to_the_configured_url(settings, redis):
    url = f"redis://{redis.get_container_host_ip()}:{redis.get_exposed_port(6379)}/0"

    async with open_redis(settings.model_copy(update={"redis_url": url})) as client:
        assert await client.ping()


async def test_bounds_every_call_by_the_timeout(settings):
    settings = settings.model_copy(update={"redis_timeout": timedelta(milliseconds=100)})

    async with open_redis(settings) as client:
        kwargs = client.connection_pool.connection_kwargs

    assert kwargs["socket_timeout"] == 0.1
    assert kwargs["socket_connect_timeout"] == 0.1
