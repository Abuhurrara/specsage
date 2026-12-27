import os
import sys

from mcp_server.client import SpecSage
from mcp_server.server import create_server


def main() -> None:
    api_key = os.environ.get("SPECSAGE_API_KEY", "").strip()
    if not api_key:
        sys.exit("Set SPECSAGE_API_KEY to an API key from the SpecSage settings page.")
    url = os.environ.get("SPECSAGE_URL", "").strip() or "http://localhost:8000"
    try:
        client = SpecSage(url, api_key)
    except ValueError as exc:
        sys.exit(str(exc))
    create_server(client).run()  # talks to the assistant over standard input and output


if __name__ == "__main__":
    main()
