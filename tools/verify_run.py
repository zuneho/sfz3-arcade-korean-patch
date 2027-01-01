"""빌드한 네 ZIP 을 창 없는 libretro 호스트로 띄워 부팅해 화면이 나오는지 본다. 인자: 산출물 폴더.

RetroArch 위치는 환경변수 PATCH_RA, 없으면 기본 경로.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

RA = Path(os.environ.get("PATCH_RA", r"D:\SteamLibrary\steamapps\common\RetroArch"))
HOST = Path(__file__).resolve().parent / "lrhost.py"
CORES = {"sfz3j": "fbneo_libretro.dll", "sfz3up": "fbneo_cpsplus2_libretro.dll",
         "sfz3dup": "fbneo_cpsplus2_libretro.dll", "sfz3exj": "fbneo_cpsplus2_libretro.dll"}
bad = []
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    for name, core in CORES.items():
        shots = Path(tmp) / name
        subprocess.run([sys.executable, "-B", str(HOST), str(RA / "cores" / core), str(Path(sys.argv[1]) / f"{name}.zip"),
                        str(RA / "system"), str(Path(tmp) / f"{name}_save"), str(shots), "1500,2700"],
                       capture_output=True, timeout=600)
        frames = sorted(shots.glob("*.png"))
        ok = len(frames) == 2 and any(len(Image.open(f).convert("RGB").getcolors(100000) or [0] * 99) > 8 for f in frames)
        print(f"{name}: {'부팅 확인' if ok else '실패'}")
        bad += [] if ok else [name]
sys.exit(1 if bad else 0)
