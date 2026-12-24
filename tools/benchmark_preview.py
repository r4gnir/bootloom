"""Time Studio's offline preview endpoint in a disposable Linux guest, one loader per process."""
import argparse
import base64
from contextlib import ExitStack
from functools import wraps
import http.client
import json
import os
from pathlib import Path
import resource
import statistics
import struct
import sys
import tempfile
import threading
from time import perf_counter
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bootloom import bootloaders, config, fonts, pngio, preview, studio


def measure(args, folder):
    root = folder / "fixture"
    root.mkdir()
    cfg = config.Config(base_dir=folder, wallpaper="builtin:solid", bootloader=args.bootloader,
                        resolution=args.resolution, mode="dark").validate()
    conf = folder / "theme.conf"
    conf.write_text(config.dump(cfg), encoding="utf-8")
    backend = bootloaders.get_backends()[args.bootloader]
    samples = preview.REFIND_SAMPLE if backend.id == "refind" else preview.SAMPLE
    if args.long_menu:
        samples = samples + preview.EXTRA_SAMPLE
    target = cfg.size()
    expected = (960, round(960 * target[1] / target[0])) if args.fast else target
    stage_ms = {}

    def timed(name, fn):
        @wraps(fn)
        def call(*pos, **kw):
            start = perf_counter()
            value = fn(*pos, **kw)
            stage_ms[name] = stage_ms.get(name, 0) + 1000 * (perf_counter() - start)
            return value
        return call

    def request(selected, mode):
        stage_ms.clear()
        body = json.dumps(dict(config=dict(bootloader=backend.id, resolution=args.resolution,
                                           wallpaper=cfg.wallpaper, mode=mode),
                               selected=selected, fast=args.fast, long_menu=args.long_menu))
        conn = http.client.HTTPConnection(*server.server_address, timeout=600)
        try:
            start = perf_counter()
            conn.request("POST", "/api/preview", body,
                         {"Content-Type": "application/json", "X-Bootloom-Token": state.token})
            response = conn.getresponse()
            result = json.loads(response.read())
            elapsed = 1000 * (perf_counter() - start)
        finally:
            conn.close()
        if response.status != 200 or result.get("bootloader") != backend.id:
            raise RuntimeError(result.get("error", "unexpected preview backend"))
        header = base64.b64decode(result["image_b64"][:32], validate=True)
        if header[:8] != pngio.PNG_SIG or struct.unpack(">II", header[16:24]) != expected:
            raise RuntimeError("unexpected PNG or render dimensions")
        if args.long_menu:
            box = result["menu_box"]
            if not box["start"] <= selected < box["start"] + box["rows"]:
                raise RuntimeError("highlight outside visible menu")
        # The two instrumented regions do not nest. Other includes fitting the
        # wallpaper before the build, handling the request and transferring JSON.
        return dict(total=elapsed, build=stage_ms.get("build", 0), render=stage_ms["render"],
                    other=elapsed - sum(stage_ms.values()))

    with ExitStack() as stack:
        stack.enter_context(patch.object(backend, "build", timed("build", backend.build)))
        stack.enter_context(patch.object(preview, "render", timed("render", preview.render)))
        server, state = studio.start_server(conf, port=0, root=str(root))
        stack.callback(state.close)
        stack.callback(server.server_close)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        stack.callback(thread.join)
        stack.callback(server.shutdown)
        first = request(0, "dark")
        selections, edits = [], []
        for i in range(args.iterations):
            index = len(samples) - 1 - i % (len(samples) - 1)
            selections.append(request(index, "dark"))
        for i in range(args.iterations):
            edits.append(request(index, "dark" if i % 2 else "light"))

    def summary(runs):
        return {"median_ms": {k: round(statistics.median(row[k] for row in runs), 2) for k in first},
                "total_ms": [round(row["total"], 2) for row in runs]}

    return dict(bootloader=backend.id, python=sys.version.split()[0], mkfont=bool(fonts.find_mkfont()),
                target=target, rendered=expected, wallpaper=cfg.wallpaper, long_menu=args.long_menu,
                first_ms={k: round(v, 2) for k, v in first.items()},
                selection=summary(selections), palette_edit=summary(edits),
                peak_process_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bootloader", required=True, choices=bootloaders.SUPPORTED_LOADERS)
    parser.add_argument("--resolution", default="3840x2160",
                        choices=("1280x720", "1920x1080", "2560x1440", "3840x2160", "1920x1200"))
    parser.add_argument("--iterations", type=int, default=3)
    parser.add_argument("--fast", action="store_true", help="Measure the reduced Studio preview")
    parser.add_argument("--long-menu", action="store_true", help="Exercise scrolling on Phase 2 builds")
    args = parser.parse_args()
    if args.iterations < 1:
        parser.error("choose at least one repeat")
    if args.long_menu and not hasattr(preview, "EXTRA_SAMPLE"):
        parser.error("this checkout lacks the long menu fixture")
    if os.geteuid() == 0:
        parser.error("run unprivileged in a disposable Linux VM")
    with tempfile.TemporaryDirectory(prefix="bootloom-benchmark-") as tmp:
        with patch.dict(os.environ, {"HOME": tmp, "XDG_DATA_HOME": tmp, "XDG_CACHE_HOME": tmp}):
            print(json.dumps(measure(args, Path(tmp)), indent=2))


if __name__ == "__main__":
    main()
