import argparse
import asyncio

import uvicorn

from .config import Settings
from .runtime import VoxLabRuntime
from .server import create_app


async def serve(mode: str | None, port: int) -> None:
    settings = Settings.from_env(mode)
    runtime = VoxLabRuntime(settings)
    app = create_app(runtime, port=port)
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="info")
    server = uvicorn.Server(config)
    print(f"VoxLab {settings.mode} : http://127.0.0.1:{port}/")
    try:
        await server.serve()
    finally:
        await runtime.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Double agent vocal local VoxLab")
    parser.add_argument("--mode", choices=["simulated", "real"], default=None)
    parser.add_argument("--port", type=int, default=8765)
    arguments = parser.parse_args()
    if not 1 <= arguments.port <= 65535:
        parser.error("Le port doit être compris entre 1 et 65535")
    try:
        asyncio.run(serve(arguments.mode, arguments.port))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
