"""Download the hand tracker for the dashboard's hand control, so it works without the internet.

    python web/get_hands.py

Puts Google's MediaPipe hand tracker (Apache 2.0, about 22 MB) in web/js/hands/. Without it, the dashboard
fetches the same files from the internet the first time you turn hand control on. Either way the camera
picture stays in your browser. Run it again with --force to download everything again.
"""

import argparse
import io
import sys
import tarfile
import urllib.request
from pathlib import Path

VERSION = "1.5.0"  # keep in step with VER in web/js/hands.js
PACKAGE = f"https://registry.npmjs.org/@mediapipe/tasks-vision/-/tasks-vision-{VERSION}.tgz"
MODEL = "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
OUT = Path(__file__).resolve().parent / "js" / "hands"

# file in the npm package -> name in web/js/hands/ (.js rather than .mjs, so every web server sends it as JavaScript)
FROM_PACKAGE = {
    "package/vision_bundle.mjs": "vision_bundle.js",
    "package/wasm/vision_wasm_internal.js": "vision_wasm_internal.js",
    "package/wasm/vision_wasm_internal.wasm": "vision_wasm_internal.wasm",
    "package/LICENSE": "LICENSE",
}


def fetch(url):
    print(f"Downloading {url}")
    with urllib.request.urlopen(url, timeout=120) as answer:
        return answer.read()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--force", action="store_true", help="download again even if the files are there")
    args = parser.parse_args(argv)
    wanted = list(FROM_PACKAGE.values()) + ["hand_landmarker.task"]
    if not args.force and all((OUT / name).is_file() for name in wanted):
        print(f"The hand tracker is already in {OUT}.")
        return 0
    OUT.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(fetch(PACKAGE)), mode="r:gz") as package:
        for inside, name in FROM_PACKAGE.items():
            (OUT / name).write_bytes(package.extractfile(inside).read())
    (OUT / "hand_landmarker.task").write_bytes(fetch(MODEL))
    print(f"Done. Hand control now loads from {OUT}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
