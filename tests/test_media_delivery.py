"""Exercise the Streamlit server's image response path, not just app widgets."""
import asyncio

import pytest
from PIL import Image
from starlette.responses import FileResponse
from streamlit.web.server.starlette.starlette_gzip_middleware import MediaAwareGZipMiddleware


@pytest.mark.parametrize("encoding", ["identity", "gzip"])
@pytest.mark.parametrize("streaming", [False, True])
def test_media_response_sends_headers_before_original_image_bytes(tmp_path, encoding, streaming):
    path = tmp_path / "xray-preview.png"
    image = Image.effect_noise((320, 640), 100).convert("RGB") if streaming else Image.new("RGB", (120, 240), "gray")
    image.save(path)
    if streaming:
        assert path.stat().st_size > FileResponse.chunk_size
    received = []

    async def endpoint(scope, receive, send):
        await FileResponse(path, media_type="image/png")(scope, receive, send)

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        if not received:
            assert message["type"] == "http.response.start", "Image body was sent before HTTP headers"
        received.append(message)

    scope = {
        "type": "http", "method": "GET", "path": "/media/xray-preview.png",
        "headers": [(b"accept-encoding", encoding.encode())],
        "asgi": {"spec_version": "2.4"}, "extensions": {},
    }
    asyncio.run(MediaAwareGZipMiddleware(endpoint)(scope, receive, send))
    assert received[0]["status"] == 200
    data = b"".join(m.get("body", b"") for m in received[1:])
    headers = dict(received[0]["headers"])
    if headers.get(b"content-encoding") == b"gzip":
        import gzip
        data = gzip.decompress(data)
    assert data == path.read_bytes()
