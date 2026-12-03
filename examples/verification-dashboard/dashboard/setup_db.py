import argparse

from dashboard.db import SQL, connect, migrate


def main():
    parser = argparse.ArgumentParser(description="Prepare a disposable E2 PostgreSQL fixture.")
    parser.add_argument("action", choices=["migrate", "seed"])
    args = parser.parse_args()
    with connect() as conn:
        if args.action == "migrate":
            migrate(conn)
        else:
            conn.execute((SQL / "seed.sql").read_text())
    print(f"{args.action}: OK")


if __name__ == "__main__":
    main()
