import asyncio
import os
import signal
import socket
import sys

import httpx


async def test_one_process_answers_requests_processes_documents_and_stops_cleanly(client):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    process = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "app.all_in_one", env={**os.environ, "PORT": str(port)}
    )
    try:
        async with asyncio.timeout(60), httpx.AsyncClient() as visitor:
            while True:
                try:
                    health = await visitor.get(f"http://127.0.0.1:{port}/health")
                    break
                except httpx.TransportError:
                    await asyncio.sleep(0.1)
            assert health.json()["database"] is True
            upload = await client.post("/api/v1/documents", files={"file": ("a.txt", b"Leave.")})
            document = f"/api/v1/documents/{upload.json()['id']}"
            while (await client.get(document)).json()["status"] != "ready":  # noqa: ASYNC110
                await asyncio.sleep(0.2)
        process.send_signal(signal.SIGTERM)
        assert await asyncio.wait_for(process.wait(), 20) == 0
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
