import argparse
import os

import uvicorn

from dashboard.api import app, dist


def main():
    parser = argparse.ArgumentParser(description="Serve the synthetic dashboard on loopback.")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if not dist.is_dir():
        parser.error("Build the web UI with npm run build in web/ first.")
    if not os.environ.get("E2_DATABASE_URL"):
        parser.error("Set E2_DATABASE_URL to a dedicated local PostgreSQL fixture.")
    uvicorn.run(app, host="127.0.0.1", port=args.port, access_log=False)


if __name__ == "__main__":
    main()
