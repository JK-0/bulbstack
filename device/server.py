"""Small HTTP server. Runs on MicroPython and on desktop Python."""
import asyncio
import json

MAX_BODY = 512
REASONS = {
    200: "OK",
    400: "Bad Request",
    404: "Not Found",
    413: "Payload Too Large",
    415: "Unsupported Media Type",
}


async def _read_request(reader):
    parts = (await reader.readline()).decode().split()
    if len(parts) != 3:
        return None
    headers = {}
    while len(headers) < 40:
        line = await reader.readline()
        if line in (b"\r\n", b"\n", b""):
            return parts[0], parts[1].split("?")[0], headers
        name, _, value = line.decode().partition(":")
        headers[name.strip().lower()] = value.strip()
    return None


class Server:
    def __init__(self, light, page_path, on_change):
        self.light = light
        self.page_path = page_path
        self.on_change = on_change

    async def handle(self, reader, writer):
        try:
            request = await asyncio.wait_for(_read_request(reader), 5)
            if request:
                await self._route(request, reader, writer)
        except (OSError, EOFError, ValueError, asyncio.TimeoutError):
            pass  # client vanished, stalled or sent garbage
        finally:
            try:
                writer.close()
                await writer.wait_closed()
            except OSError:
                pass

    async def _route(self, request, reader, writer):
        method, path, headers = request
        if method == "GET" and path == "/":
            await self._send_page(writer)
        elif method == "GET" and path == "/api/state":
            await self._send_json(writer, 200, self.light.state)
        elif method == "POST" and path == "/api/state":
            status, reply = await self._update(headers, reader)
            await self._send_json(writer, status, reply)
        else:
            await self._send_json(writer, 404, {"error": "not found"})

    async def _update(self, headers, reader):
        try:
            length = int(headers.get("content-length", "0"))
            if length < 0:
                raise ValueError("bad Content-Length")
            # Read the body even when rejecting it: closing a connection with
            # unread data resets it, and the client may never see the error.
            body = await asyncio.wait_for(
                reader.readexactly(min(length, MAX_BODY * 4)), 5
            )
            if length > MAX_BODY:
                return 413, {"error": "request too large"}
            # Requiring JSON stops other websites from posting here through the
            # user's browser: it forces a CORS check, which this server never
            # grants.
            if headers.get("content-type", "").split(";")[0] != "application/json":
                return 415, {"error": "use Content-Type: application/json"}
            self.light.update(json.loads(body))
        except ValueError as e:
            return 400, {"error": str(e)}
        self.on_change()
        return 200, self.light.state

    async def _head(self, writer, status, content_type):
        head = "HTTP/1.1 %d %s\r\nContent-Type: %s\r\nConnection: close\r\n\r\n"
        writer.write((head % (status, REASONS[status], content_type)).encode())
        await writer.drain()

    async def _send_json(self, writer, status, data):
        await self._head(writer, status, "application/json")
        writer.write(json.dumps(data).encode())
        await writer.drain()

    async def _send_page(self, writer):
        await self._head(writer, 200, "text/html; charset=utf-8")
        with open(self.page_path, "rb") as f:
            while True:
                chunk = f.read(1024)
                if not chunk:
                    break
                writer.write(chunk)
                await writer.drain()
