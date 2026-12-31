"""The screen moved: python3 pensia.py opens it. This file keeps the earlier instructions working."""
import os
import runpy

runpy.run_path(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pensia.py"), run_name="__main__")
