"""Start Sift:  .venv\\Scripts\\python.exe run.py [--port 8620] [--open]"""
import argparse
import os
import sys
import threading
import webbrowser

import uvicorn

if __name__ == "__main__":
    HERE = os.path.dirname(os.path.abspath(__file__))
    os.chdir(HERE)
    sys.path.insert(0, HERE)
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8620)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--open", action="store_true")
    a = ap.parse_args()
    if a.open:
        threading.Timer(1.5, lambda: webbrowser.open(f"http://{a.host}:{a.port}/")).start()
    uvicorn.run("app:app", host=a.host, port=a.port, log_level="warning")
