"""Several app processes starting at once on a brand-new installation (the
Docker image runs two gunicorn workers) must all start, and must agree on
the secret key and the setup code."""
import multiprocessing as mp
import os
import shutil
import tempfile
import unittest


def _start(instance, barrier, results):
    os.environ.pop("OPENPMS_SECRET_KEY", None)
    os.environ.pop("OPENPMS_SETUP_CODE", None)
    os.environ["OPENPMS_INSTANCE"] = instance
    os.environ["OPENPMS_DATABASE"] = os.path.join(instance, "openpms.db")
    from openpms import create_app
    barrier.wait()
    try:
        app = create_app()
        results.put(("ok", app.config["SECRET_KEY"], app.config.get("SETUP_CODE")))
    except Exception as e:  # reported to the test, which fails
        results.put(("error", f"{type(e).__name__}: {e}", None))


class StartingTogether(unittest.TestCase):
    PROCESSES, RUNS = 8, 5

    def test_processes_starting_together(self):
        ctx = mp.get_context("fork") if "fork" in mp.get_all_start_methods() else mp.get_context()
        for _ in range(self.RUNS):
            instance = tempfile.mkdtemp()
            self.addCleanup(shutil.rmtree, instance, True)
            barrier, results = ctx.Barrier(self.PROCESSES), ctx.Queue()
            procs = [ctx.Process(target=_start, args=(instance, barrier, results)) for _ in range(self.PROCESSES)]
            for p in procs:
                p.start()
            got = [results.get(timeout=60) for _ in procs]
            for p in procs:
                p.join(timeout=60)
            self.assertEqual([g[1] for g in got if g[0] == "error"], [], "every process starts")
            self.assertEqual(len({g[1] for g in got}), 1, "one secret key")
            self.assertEqual(len({g[2] for g in got}), 1, "one setup code")


if __name__ == "__main__":
    unittest.main()
