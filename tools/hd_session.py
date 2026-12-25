"""Isolated, uncapped run of the build with the HD frame on (capture and tests)."""
import json, os, shutil, socket, subprocess, sys, tempfile, time
from contextlib import contextmanager
from pathlib import Path
from drive import Game

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build" / os.environ.get("AD_TEST_BUILD", "recomp-tr")
ROM = ROOT / "build" / "rom" / "ad-tr.md"
PACK = ROOT / "build" / "hd" / "pack.bin"
BOOT = [("START", 120), ("DOWN", 20), ("DOWN", 20), ("A", 200), ("A", 200), ("A", 200),
        ("UP", 30), ("A", 1000), ("A", 260)]


class HdGame(Game):
    folder = None

    def call(self, cmd, **kw):
        reply = super().call(cmd, **kw)
        if not reply.get("ok", True):
            raise RuntimeError(f"{cmd}: {reply}")
        return reply

    def wait(self, n):
        end = self.frame() + n
        while self.frame() < end:
            pass

    def shot(self, path):
        path = Path(path).resolve()
        self.call("screenshot", path=str(path))
        hd = path.with_name(path.name + ".hd.png") if not path.name.endswith(".png") else path.with_name(path.stem + ".hd.png")
        t = time.time()
        while not hd.exists() and time.time() - t < 5:
            time.sleep(0.01)
        self.wait(2)

    def until_map(self, limit=60):
        t = time.time()
        while b"map reached" not in self.log.read_bytes():
            if time.time() - t > limit:
                raise RuntimeError("quick start did not reach the map")
            time.sleep(0.02)
        self.wait(30)

    def dump(self, path):
        Path(path).with_suffix(".ram").write_bytes(self.ram())
        Path(path).with_suffix(".json").write_text(json.dumps(self.call("vdp_state", include="vram,cram,vsram")))


@contextmanager
def session(boot=None, env=None, build=BUILD, turbo=True, start="0", script=None, files=()):
    """start: scenario number or "campaign" (AD_START, straight to the map); boot: play the menus
    instead; script: an input script of your own (compare_runs.py), which may end the game; files: copied
    into its data folder (saves)."""
    with tempfile.TemporaryDirectory(prefix="ad-hd-", ignore_cleanup_errors=True) as folder:
        path = Path(folder)
        for name in ("ADRecomp.exe", "SDL2.dll"):
            shutil.copyfile(build / name, path / name)
        for file in files:
            shutil.copy(file, path)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        (path / "debug.ini").write_text(f"port={port}\n", encoding="ascii")
        route = ["WAIT 600"] if boot else []
        for button, delay in boot or ():
            route += [f"PRESS {button} 6", f"WAIT {delay}"]
        if script is None:
            script = path / "boot.input"
            script.write_text("\n".join(route) + "\n", encoding="ascii")
        full = dict(os.environ, SDL_AUDIODRIVER="dummy", SDL_VIDEODRIVER="dummy", SDL_RENDER_DRIVER="software",
                    GENESIS_HD_PACK=str(PACK), GENESIS_HD_MARGIN="39", AD_LANG="zh", GENESIS_USER_DIR=folder,
                    AD_HD_ART=os.environ.get("AD_HD_ART", str(ROOT / "build" / "hd" / "art.bin")))
        if boot is None:
            full["AD_START"] = str(start)
        full.update(env or {})
        args = [path / "ADRecomp.exe", ROM, "--input-script", script] + (["--turbo"] if turbo else [])
        with open(path / "runner.log", "wb") as log, subprocess.Popen(
                args, cwd=path, env=full, stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW) as proc:
            try:
                game = HdGame(port, wait=15)
                game.folder, game.proc = path, proc
                game.log = path / "runner.log"
                game.sock.settimeout(30)
                if boot is None:
                    game.until_map()
                yield game
                if proc.poll() is None:
                    game.call("quit")
                asked = time.time()
                proc.wait(timeout=60)
                if time.time() - asked > 5:
                    print(f"note: quitting took {time.time() - asked:.1f} s")
            finally:
                if proc.poll() is None:
                    proc.terminate()
