"""Bounded asynchronous HTTP GET checks for a trusted local operator."""
import asyncio
import time
from urllib.parse import urlsplit
import httpx


def validate_url(value):
    value=value.strip()
    if len(value)>2048 or any(c.isspace() for c in value):
        raise ValueError('Invalid URL.')
    try:
        url=urlsplit(value)
        if url.scheme not in ('http','https') or not url.hostname or url.username is not None or url.password is not None or url.fragment:
            raise ValueError('Use an HTTP(S) URL without credentials or fragments.')
        if url.port is not None and not 1<=url.port<=65535:
            raise ValueError('Invalid port.')
        httpx.URL(value)
    except (ValueError,httpx.InvalidURL) as exc:
        raise ValueError('Use a valid HTTP(S) URL without credentials or fragments.') from exc
    return value


async def probe(client, url):
    start=time.perf_counter()
    code=None
    try:
        # Measure time to response headers, not full response download.
        async with asyncio.timeout(8):
            async with client.stream('GET',url,follow_redirects=False) as response:
                code=response.status_code
                ok=200<=code<300
                error='' if ok else f'HTTP {code}'
    except (httpx.TimeoutException,TimeoutError):
        ok=False; error='Request timed out'
    except httpx.HTTPError as exc:
        ok=False; error=type(exc).__name__
    return {'status_code':code,'ok':ok,'error':error,'latency_ms':round((time.perf_counter()-start)*1000,2)}


class Monitor:
    def __init__(self,store,client,interval=15):
        self.store=store; self.client=client; self.interval=interval
        self.lock=asyncio.Lock(); self.sem=asyncio.Semaphore(5)

    async def check_all(self):
        async with self.lock:
            endpoints=await asyncio.to_thread(self.store.endpoints)
            async def check(endpoint):
                async with self.sem:
                    result=await probe(self.client,endpoint['url'])
                    await asyncio.to_thread(self.store.record,endpoint['id'],result)
            await asyncio.gather(*(check(e) for e in endpoints if e['enabled']))

    async def run(self):
        while True:
            await self.check_all()
            await asyncio.sleep(self.interval)
