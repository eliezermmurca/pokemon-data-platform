"""Sobe o servidor web: python -m pokemon_platform.web [--host H] [--port P]."""

import argparse

import uvicorn

from pokemon_platform.web.app import create_app


def main() -> None:
    parser = argparse.ArgumentParser(description="Servidor web da Pokémon Data Platform")
    parser.add_argument("--host", default="127.0.0.1", help="127.0.0.1 = só este computador")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    print(f"Abrindo em http://{args.host}:{args.port}  (API: /docs)  Ctrl+C para parar")
    uvicorn.run(create_app(), host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
