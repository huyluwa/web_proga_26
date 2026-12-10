import http.client
import json
import threading
from contextlib import contextmanager
from functools import partial
from http.server import ThreadingHTTPServer


@contextmanager
def api_server(handler, service, **options):
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(handler, service=service, **options)) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


def send(port, method, path, data=None, *, raw=None, headers=None):
    headers = dict(headers or {})
    if data is not None:
        raw = json.dumps(data).encode("utf-8")
        headers.setdefault("Content-Type", "application/json")
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request(method, path, raw, headers)
        response = connection.getresponse()
        payload = response.read()
        return response.status, response.headers, json.loads(payload) if payload else None
    finally:
        connection.close()
