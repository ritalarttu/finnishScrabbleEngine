import argparse

from .server import serve


def main():
    parser = argparse.ArgumentParser(prog="finnish_scrabble", description="Suomenkielinen Scrabble selaimessa")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true", help="älä avaa selainta automaattisesti")
    args = parser.parse_args()
    serve(args.port, open_browser=not args.no_browser)


if __name__ == "__main__":
    main()
