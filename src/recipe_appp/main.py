from __future__ import annotations

import argparse
from collections.abc import Sequence

import uvicorn


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the NutriWell Kitchen FastAPI backend.")
    parser.add_argument("--host", default="127.0.0.1", help="Host interface for the API server.")
    parser.add_argument("--port", default=8000, type=int, help="Port for the API server.")
    parser.add_argument(
        "--reload",
        action="store_true",
        help="Reload the server when source files change. Use only for local development.",
    )
    return parser


def run(argv: Sequence[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    uvicorn.run(
        "recipe_appp.api:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
    )


if __name__ == "__main__":
    run()
