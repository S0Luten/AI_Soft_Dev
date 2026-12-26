import asyncio
import json

import httpx
from websockets.asyncio.server import serve

from clients.comfyui import Comfy


async def test_progress_filters_and_reconnects():
    connections = 0
    observed = []
    finished = asyncio.Event()

    async def socket_handler(socket):
        nonlocal connections
        connections += 1
        await socket.send(
            json.dumps(
                {
                    "type": "progress",
                    "data": {
                        "prompt_id": "unrelated",
                        "value": 99,
                        "max": 100,
                    },
                }
            )
        )
        if connections == 2:
            await socket.send(
                json.dumps(
                    {
                        "type": "progress",
                        "data": {
                            "prompt_id": "mine",
                            "value": 4,
                            "max": 10,
                        },
                    }
                )
            )
            await finished.wait()

    def history(request):
        result = {"mine": {"outputs": {"1": {"images": [{"filename": "result.png"}]}}}}
        return httpx.Response(200, json=result if observed else {})

    def progress(step, total):
        observed.append((step, total))
        finished.set()

    async with serve(socket_handler, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        transport = httpx.MockTransport(history)
        async with httpx.AsyncClient(
            base_url=f"http://127.0.0.1:{port}", transport=transport
        ) as http:
            result = await asyncio.wait_for(Comfy(http).wait("mine", progress), 8)
    assert connections == 2
    assert observed == [(4, 10)]
    assert result == [{"filename": "result.png"}]
