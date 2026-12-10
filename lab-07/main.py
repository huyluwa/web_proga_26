import logging
import os
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path


from transfers import TransferHandler, TransferRepository, TransferService


def main():
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(message)s",
    )
    host = os.getenv("APP_HOST", "127.0.0.1")
    port = int(os.getenv("APP_PORT", "8080"))
    db_path = Path(os.getenv("DB_PATH", "data/users.sqlite3"))
    db_path.parent.mkdir(parents=True, exist_ok=True)

    repository = TransferRepository(db_path)
    repository.initialize()
    origins = os.getenv("ALLOWED_ORIGINS", f"http://127.0.0.1:{port},http://localhost:{port}")
    handler = partial(
        TransferHandler,
        service=TransferService(repository),
        secure_cookies=os.getenv("SECURE_COOKIES", "0") == "1",
        allowed_origins={origin.strip() for origin in origins.split(",") if origin.strip()},
        public_prefix=os.getenv("PUBLIC_PREFIX", ""),
    )
    with ThreadingHTTPServer((host, port), handler) as server:
        logging.info("Listening on %s:%s", *server.server_address)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            logging.info("Server stopped")


if __name__ == "__main__":
    main()
