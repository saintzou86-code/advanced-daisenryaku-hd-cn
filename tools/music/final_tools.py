import subprocess, re
from pathlib import Path
FF = str(next(Path.home().glob("AppData/Local/ad-hd-venv/Lib/site-packages/imageio_ffmpeg/binaries/ffmpeg*.exe")))
def loud(p): r = subprocess.run([FF, "-i", str(p), "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True, errors="replace").stderr; return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", r)[-1]), float(re.findall(r"Peak:\s+(-?[\d.]+) dBFS", r)[-1])
