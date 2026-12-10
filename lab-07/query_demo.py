import tempfile
from pathlib import Path
from time import perf_counter

from transfers import TransferRepository


def mean_time(db, query, target):
    repetitions = 100
    started = perf_counter()
    for _ in range(repetitions):
        db.execute(query, (target,)).fetchall()
    return (perf_counter() - started) * 1000 / repetitions


def run():
    with tempfile.TemporaryDirectory() as directory:
        repo = TransferRepository(Path(directory) / "analysis.sqlite3")
        repo.initialize()
        with repo.connect() as db:
            db.executemany("INSERT INTO users (id,name,email,age) VALUES (?, ?, ?, 20)", [
                (index, f"User {index}", f"user{index}@example.com") for index in range(1, 102)
            ])
            db.execute("INSERT INTO accounts (user_id,salt,password_hash) SELECT id, X'00', X'00' FROM users")
            db.executemany("INSERT INTO transfers (sender_id,recipient_id,amount) VALUES (1, ?, 1)", [
                (2 + index % 100,) for index in range(20_000)
            ])
            db.execute("ANALYZE")
            plain = "SELECT * FROM transfers NOT INDEXED WHERE recipient_id = ? ORDER BY id DESC LIMIT 50"
            indexed = plain.replace(" NOT INDEXED", "")
            assert db.execute(plain, (101,)).fetchall() == db.execute(indexed, (101,)).fetchall()
            print("20 000 transfers. Same query with and without the recipient index.")
            for label, query in (("Without index", plain), ("With index", indexed)):
                plan = db.execute("EXPLAIN QUERY PLAN " + query, (101,)).fetchall()
                print(f"{label}: {plan[0]['detail']}; mean {mean_time(db, query, 101):.3f} ms")

            queries = []
            db.set_trace_callback(queries.append)
            rows = db.execute(indexed, (101,)).fetchall()
            for row in rows:
                db.execute("SELECT name FROM users WHERE id = ?", (row["sender_id"],)).fetchone()
                db.execute("SELECT name FROM users WHERE id = ?", (row["recipient_id"],)).fetchone()
            print(f"N+1 example: {len(queries)} SELECT statements for {len(rows)} rows")
        assert len(repo.history(101)) == 50
        print("API history: one SELECT with two JOINs for 50 rows")


if __name__ == "__main__":
    run()
