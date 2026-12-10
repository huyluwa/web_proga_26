import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer



class HelloHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def reply(self):
        path = self.path.partition("?")[0]
        if path == "/":
            status, body = 200, {"message": "Hello, web!"}
        elif path == "/health":
            status, body = 200, {"status": "ok"}
        else:
            status, body = 404, {"error": "Route not found"}
        payload = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        if self.command == "GET":
            self.wfile.write(payload)

    do_GET = do_HEAD = reply


if __name__ == "__main__":
    host = os.getenv("APP_HOST", "127.0.0.1")
    port = int(os.getenv("APP_PORT", "8080"))
    with ThreadingHTTPServer((host, port), HelloHandler) as server:
        print(f"Listening on {server.server_address[0]}:{server.server_address[1]}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
