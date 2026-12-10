import http.client
import json
import ssl
import sys


def verify(connection, method, path, status, headers=None):
    connection.request(method, path, headers=headers or {})
    response = connection.getresponse()
    payload = response.read()
    assert response.status == status, (method, path, response.status, payload)
    print(f"{method} {path} -> {response.status}")
    return response.headers, payload


def main(certificate):
    http = http.client.HTTPConnection("localhost", 8080, timeout=5)
    try:
        headers, _ = verify(http, "GET", "/api/health", 308)
        assert headers["Location"] == "https://localhost:8443/api/health"
    finally:
        http.close()

    context = ssl.create_default_context(cafile=certificate)
    https = http.client.HTTPSConnection("localhost", 8443, context=context, timeout=5)
    try:
        headers, _ = verify(https, "GET", "/", 200)
        assert headers["Content-Type"].startswith("text/html")
        verify(https, "GET", "/app.js", 200)
        _, payload = verify(https, "GET", "/api/health", 200)
        assert json.loads(payload) == {"status": "ok"}
        _, payload = verify(https, "GET", "/api/openapi.json", 200)
        assert json.loads(payload)["servers"] == [{"url": "/api"}]
        verify(https, "GET", "/api/profile", 401)

        preflight = {"Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "Content-Type"}
        origin = "https://localhost:5173"
        headers, _ = verify(https, "OPTIONS", "/api/auth/login", 204, {**preflight, "Origin":origin})
        assert headers["Access-Control-Allow-Origin"] == origin
        assert headers["Access-Control-Allow-Credentials"] == "true"
        headers, _ = verify(https, "OPTIONS", "/api/auth/login", 403, {**preflight, "Origin":"https://other.invalid"})
        assert headers.get("Access-Control-Allow-Origin") is None
    finally:
        https.close()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python smoke_proxy.py localhost.crt")
    main(sys.argv[1])
