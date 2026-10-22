"""Run the new development API on loopback only."""

import uvicorn

from main_app.app import create_app


if __name__ == "__main__":
    uvicorn.run(create_app(), host="127.0.0.1", port=8001)
