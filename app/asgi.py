"""ASGI cho web/API hiện có: Uvicorn nhận HTTP, handler chỉ xử lý nghiệp vụ."""

import asyncio
from email.message import Message
from email.parser import BytesParser
import io
import os
from urllib.parse import parse_qs, urlparse

import server
import demo


class WebHandler(server.Handler):
    HTTPS = True

    def do_GET(self):
        url = urlparse(self.path)
        if url.path.startswith("/api/demo/"):
            if not demo.enabled():
                return self._json({"loi": "Không tìm thấy"}, 404)
            if url.path == "/api/demo/thong-tin":
                return self._json(demo.info(server))
            if url.path == "/api/demo/mau":
                value = parse_qs(url.query).get("m", [""])[0]
                people = demo.fixture_people(server)
                if len(people) == 3 and value and value == people[2]["chuoi"]:
                    record, errors = server.kiem_tra(demo.sample_payload(server, people[2], 2), server.doc_cau_hinh())
                    return self._json(record) if not errors else self._json({"loi": "Mẫu chưa sẵn sàng"}, 503)
                return self._json({"loi": "Không có phiếu mẫu này"}, 404)
            return self._json({"loi": "Không tìm thấy"}, 404)
        if (url.path == "/" and not any(key in parse_qs(url.query) for key in ("m", "cty", "le", "k"))) or url.path in ("/quanly", "/quanly/"):
            return self._static("/quan-ly.html")
        if demo.enabled() and url.path in ("/demo", "/demo/"):
            return self._static("/demo.html")
        if url.path in ("/demo", "/demo/"):
            return self._json({"loi": "Không tìm thấy"}, 404)
        return super().do_GET()

    def do_POST(self):
        if urlparse(self.path).path.startswith("/api/demo/"):
            if not demo.enabled():
                return self._json({"loi": "Không tìm thấy"}, 404)
            if urlparse(self.path).path == "/api/demo/dang-nhap":
                body = self._doc_json()
                if body is not None:
                    return demo.login(self, server, body)
                return
            return self._json({"loi": "Không tìm thấy"}, 404)
        return super().do_POST()

    def log_message(self, *args):
        # URL có thể có mã mời. Không đưa query/cookie/body vào access log.
        return


def execute(scope, body):
    handler = object.__new__(WebHandler)
    handler.command = scope["method"]
    path = scope.get("raw_path", scope["path"].encode("utf-8"))
    handler.path = path.decode("ascii") + ("?" + scope["query_string"].decode("ascii") if scope.get("query_string") else "")
    handler.request_version = "HTTP/1.1"
    handler.requestline = f"{handler.command} {handler.path} HTTP/1.1"
    handler.client_address = scope.get("client") or ("khong-ro", 0)
    handler.headers = Message()
    for name, value in scope.get("headers", []):
        # Chỉ tin địa chỉ client từ ASGI server, không đọc X-Forwarded-For trực tiếp.
        if name.lower() not in (b"x-forwarded-for", b"content-length"):
            handler.headers[name.decode("latin-1")] = value.decode("latin-1")
    handler.headers["Content-Length"] = str(len(body))
    handler.rfile, handler.wfile = io.BytesIO(body), io.BytesIO()
    handler.close_connection = True
    if handler.command == "GET":
        handler.do_GET()
    elif handler.command == "POST":
        handler.do_POST()
    else:
        handler._json({"loi": "Phương thức không được hỗ trợ"}, 405)
    header, response = handler.wfile.getvalue().split(b"\r\n\r\n", 1)
    first, fields = header.split(b"\r\n", 1)
    status = int(first.split(b" ")[1])
    headers = [(k.lower().encode("latin-1"), v.encode("latin-1")) for k, v in BytesParser().parsebytes(fields).items()]
    return status, headers, response


def startup():
    if not server.postgres_store():
        raise RuntimeError("Web triển khai cần DATABASE_URL; không tự rơi về SQLite.")
    if server.bo_qua_mat_khau():
        raise RuntimeError("Tắt cho_mat_khau_rong trong cấu hình trước khi triển khai.")
    public_url = os.environ.get("KSK_PUBLIC_URL", "")
    if urlparse(public_url).scheme != "https" or not urlparse(public_url).netloc:
        raise RuntimeError("KSK_PUBLIC_URL phải là địa chỉ HTTPS của ứng dụng.")
    server.SAU_PROXY, server.BV_TU_XA, server.KHONG_MO_FILE = True, True, True
    server.chuan_bi_ma_hoa()


async def app(scope, receive, send):
    if scope["type"] == "lifespan":
        while True:
            event = await receive()
            if event["type"] == "lifespan.startup":
                try:
                    await asyncio.to_thread(startup)
                except Exception:
                    await send({"type": "lifespan.startup.failed", "message": "Không khởi động được: kiểm tra DB, migration, cấu hình và khóa."})
                    return
                await send({"type": "lifespan.startup.complete"})
            elif event["type"] == "lifespan.shutdown":
                await send({"type": "lifespan.shutdown.complete"})
                return
    elif scope["type"] == "http":
        if scope["path"] == "/healthz":
            try:
                store = server.postgres_store()
                if store is None:
                    raise RuntimeError("no DB")
                def ping():
                    with store.connection() as con:
                        con.execute("SELECT 1")
                await asyncio.to_thread(ping)
                status, response = 200, b'{"status":"ok"}'
            except Exception:
                status, response = 503, b'{"status":"unavailable"}'
            await send({"type": "http.response.start", "status": status, "headers": [(b"content-type", b"application/json"), (b"cache-control", b"no-store")]})
            await send({"type": "http.response.body", "body": response})
            return
        public_host = urlparse(os.environ.get("KSK_PUBLIC_URL", "")).netloc.lower()
        actual_host = dict(scope.get("headers", [])).get(b"host", b"").decode("latin-1").lower()
        if public_host and actual_host != public_host:
            await send({"type": "http.response.start", "status": 400, "headers": []})
            await send({"type": "http.response.body", "body": b"Invalid host"})
            return
        body = bytearray()
        while True:
            event = await receive()
            if event["type"] == "http.disconnect":
                return
            body.extend(event.get("body", b""))
            if len(body) > server.MAX_ANH:
                await send({"type": "http.response.start", "status": 413, "headers": []})
                await send({"type": "http.response.body", "body": b"Request too large"})
                return
            if not event.get("more_body"):
                break
        try:
            status, headers, response = await asyncio.to_thread(execute, scope, bytes(body))
        except Exception:
            status, headers, response = 500, [(b"content-type", b"application/json")], b'{"error":"storage_or_server_error"}'
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": response})
    elif scope["type"] == "websocket":
        await send({"type": "websocket.close", "code": 1008})
