"""Black Luxury browser coverage using the shared collection scenarios."""
import asyncio
import sys

from acceptance import URL
from liquid_glass import main


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else URL, design="black"))
