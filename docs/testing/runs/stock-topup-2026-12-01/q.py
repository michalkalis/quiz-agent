"""READ-ONLY ad-hoc query against prod (via the SSH tunnel on :15432).
Usage: q.py "<sql>"   prints rows."""
import asyncio
import os
import sys


async def main():
    import asyncpg

    dsn = os.environ["LIVE_DSN"]
    c = await asyncpg.connect(dsn, ssl=False)
    await c.execute("set default_transaction_read_only=on")
    for r in await c.fetch(sys.argv[1]):
        print(" | ".join(str(v) for v in r.values()))


asyncio.run(main())
