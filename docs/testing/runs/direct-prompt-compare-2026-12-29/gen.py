"""generate_pack.py with an optional audience on the order (AUDIENCE env); everything else is the live pipeline of the arm's own code."""
import os, runpy, sys
api = os.environ["API"]; sys.path.insert(0, api); sys.path.insert(0, api + "/scripts")
a = os.environ.get("AUDIENCE")
if a:
    from app.orchestrator import pack_generator as pg
    real = pg.PackGenerator.run
    def run(self, order, *x, **k):
        order.audience = a
        return real(self, order, *x, **k)
    pg.PackGenerator.run = run
sys.argv[0] = api + "/scripts/generate_pack.py"
runpy.run_path(sys.argv[0], run_name="__main__")
