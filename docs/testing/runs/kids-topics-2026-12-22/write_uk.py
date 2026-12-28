"""Ukrainian rows for the six older topics from the checked English ones (topics.UK_ONLY); same adapt step as write.py."""
import sys; sys.argv = ["write.py", "1", "none-of-the-cells"]
import write, concurrent.futures as cf
with cf.ThreadPoolExecutor(2) as ex:
    for r in ex.map(lambda c: write.adapt(c, "uk"), write.UK_ONLY): print(r, flush=True)
