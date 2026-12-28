"""Battle simulator: a real battle of the game in an isolated instance.

    python tools/battle.py          original graphics (JP build), all units      battle.bat
    python tools/battle.py --hd     HD build, only units with HD art             battle-hd.bat
"""
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import tkinter as tk
import tomllib
import unicodedata
import zlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from functools import cache
from tkinter import messagebox, ttk

import adtext
from drive import Game

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build" / "recomp-jp"
ROM = ROOT.parent / "AD-jp-native" / "ad-jp.md"
TERRAIN = {"森林": 2, "平原": 1, "沙漠": 5, "山地": 6, "城市": 8, "海面": 34, "道路": 3, "荒地": 4, "河流": 7,
           "机场": 0x11, "首都": 0x1A, "港口": 0x23, "桥梁": 0x2C, "要塞": 0x2E, "沼泽": 0x2F, "铁路": 0x36, "树篱": 0x40}
# $FFCDAA, weather of a battle, and $FFCDAB, the ground (docs/notes/hd-art.md, "Battle backdrops").
WEATHER = {"晴": 0, "雨": 2, "暴风": 3, "雪": 4, "大雪": 5}
GROUND = {"干燥": 0, "泥泞": 1, "积雪": 3, "冰封": 5}
CLASSES = (
    "战斗机 战斗轰炸机 截击机 舰载战斗机 攻击机 舰载攻击机 俯冲轰炸机 鱼雷机 舰载鱼雷机 "
    "直升机 运输机 轰炸机 反潜机 装甲车 轻型坦克 坦克 巡洋坦克 步兵坦克 坦克歼击车 "
    "自行反坦克炮 喷火坦克 自行重步兵炮 自行火炮 自行火箭炮 防空坦克 自行高射炮 "
    "运输车 补给车 工程车 牵引反坦克炮 牵引火炮 牵引火箭炮 牵引高射炮 工事 列车 "
    "装甲列车 步兵 水面舰艇 航母 登陆舰 补给舰 潜艇 巡航导弹 战略导弹"
).split()
# The other enemy units of scenario 0, and the record of a lost unit: within range the game would aim at the
# nearest, not at the defender.
OTHERS = tuple(0xFFB000 + 24 * slot for slot in (8, 9, 10, 12, 13))
GONE = b"\xff" + bytes(15) + b"\x80" + bytes(7)
ALIASES = {296: "一号坦克 A 型", 305: "35(t) 坦克", 634: "掷弹兵 1939", 669: "骑兵",
           671: "驱逐舰", 672: "轻巡洋舰", 673: "重巡洋舰", 674: "战列舰", 675: "战列巡洋舰"}


@dataclass(frozen=True)
class Weapon:
    slot: int
    name: str
    ammo: int
    distance: int

    @property
    def label(self):
        return f"{self.slot+1} · {self.name}  |  弹 {self.ammo}  |  {self.distance} 格"


@dataclass(frozen=True)
class Unit:
    number: int
    label: str
    record: bytes
    weapons: tuple[Weapon, ...]


def normalize(text):
    return unicodedata.normalize("NFKC", text).replace("―", "-")


@cache
def catalog():
    rom = ROM.read_bytes()
    if zlib.crc32(rom) != 0xE0D5E18A:
        raise RuntimeError("需要日版 Rev A ROM (CRC32 E0D5E18A)")
    chars = adtext.load_charmap()
    with (ROOT / "translation" / "script" / "names-units.toml").open("rb") as file:
        names = tomllib.load(file)["names"]
    with (ROOT / "translation" / "script" / "names-weapons.toml").open("rb") as file:
        translations = {key.strip(): value for key, value in tomllib.load(file)["names"].items()}
    _, offset, size, step, _ = next(row for row in adtext.TEXT_TABLES if row[0] == "weapons")
    weapon_names = []
    for pos in range(offset, offset + size * step, step):
        jp = adtext.decode(rom[pos:pos+step], chars).strip()
        weapon_names.append(normalize(translations.get(jp, jp)))
    _, base, count, stride, _ = next(row for row in adtext.TEXT_TABLES if row[0] == "units")
    units = []
    for number in range(count):
        start = base + number * stride
        data = rom[start:start+stride]
        jp = adtext.decode(data[:8], chars).strip()
        title = ALIASES.get(number, normalize(names.get(jp, jp)))
        label = f"{number:03}  {title} · {CLASSES[data[22]]}"
        if title != normalize(jp):
            label += f" / {normalize(jp)}"
        # Four 16-bit references into the JP weapon table (14 bytes per record).
        weapons = [0x30D96 + 14 * int.from_bytes(data[j:j+2], "big") for j in range(26, 34, 2)]
        ammo = bytes(rom[w+10] for w in weapons)
        record = number.to_bytes(2, "big") + bytes([10, data[12]]) + ammo
        # Slot four is counter-only (game error 7). Zero-range stores use other commands.
        choices = tuple(Weapon(slot, weapon_names[rom[w]], ammo[slot], rom[w+9] >> 4)
                        for slot, w in enumerate(weapons[:3]) if ammo[slot] and rom[w+9] >= 16)
        units.append(Unit(number, label, record, choices))
    return units


class BattleGame(Game):
    def call(self, cmd, **kw):
        reply = super().call(cmd, **kw)
        if not reply.get("ok"):
            raise RuntimeError(f"{cmd}: {reply}")
        return reply

    def wait(self, n):
        # Uncapped rendering can advance several frames during drive.py's 5 ms sleep.
        end = self.frame() + n
        while self.frame() < end:
            pass

    def write(self, addr, data):
        self.call("write_memory", addr=hex(addr), hex=data.hex())
        if self.mem(addr, len(data)) != data:
            raise RuntimeError(f"Write failed at {addr:#x}")


@contextmanager
def runner():
    with tempfile.TemporaryDirectory(prefix="ad-battle-") as folder:
        path = Path(folder)
        for name in ("ADRecomp.exe", "SDL2.dll"):
            shutil.copyfile(BUILD / name, path / name)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        (path / "debug.ini").write_text(f"port={port}\n", encoding="ascii")
        # Drive the title menu at fixed frames, independent of TCP connection latency.
        route = ["WAIT 600"]
        for button, delay in [("START", 120), ("DOWN", 20), ("DOWN", 20), ("A", 200),
                              ("A", 200), ("A", 200), ("UP", 30), ("A", 1000), ("A", 260)]:
            route.extend([f"PRESS {button} 6", f"WAIT {delay}"])
        script = path / "boot.input"
        script.write_text("\n".join(route) + "\n", encoding="ascii")
        env = dict(os.environ, SDL_AUDIODRIVER="dummy", SDL_VIDEODRIVER="dummy",
                   SDL_RENDER_DRIVER="software")
        with (open(path / "runner.log", "wb") as log,
              subprocess.Popen([path / "ADRecomp.exe", ROM, "--benchmark", "40000",
                                "--input-script", script],
                               cwd=path, env=env, stdout=log, stderr=log,
                               creationflags=subprocess.CREATE_NO_WINDOW) as proc):
            try:
                game = BattleGame(port, wait=5)
                game.sock.settimeout(5)
                with game.sock, game.f:
                    if proc.poll() is not None:
                        raise RuntimeError("ADRecomp 启动失败")
                    yield game, path
                    game.call("quit")
                    proc.wait(timeout=3)
            finally:
                if proc.poll() is None:
                    proc.terminate()


def prepare(g, attacker, defender, terrain, weapon, weather=(0, 0), shift=0):
    g.wait(max(0, 2900 - g.frame()))
    if g.cursor() != (24, 31):
        raise RuntimeError("Scenario 0 not ready")
    # Keep the two army slots, but attack without moving (also works for emplacements).
    for addr, kind in [(0xFFB000, 296), (0xFFB108, 669)]:
        if g.mem(addr+2, 2) != kind.to_bytes(2, "big"):
            raise RuntimeError("首关单位记录与预期不符")
    distance = weapon.distance
    g.write(0xFFB002, attacker.record)
    g.write(0xFFB109, bytes([27 + distance]) + defender.record)
    g.write(0xFFB118, b"\0")  # reveal the target even outside the initial sight radius
    for addr in OTHERS:
        g.write(addr, GONE)
    g.write(0xFFA000 + 34 * 64 + 27, bytes([terrain]) * (distance + 1))
    g.write(0xFFCDAA, bytes(weather))
    if not g.goto_hex(27, 34):
        raise RuntimeError("Cannot select attacker")
    g.wait(60 + shift)
    g.press("A", after=180)
    g.press("DOWN", hold=2, after=50)  # A longer press can auto-repeat past Attack.
    g.press("A", after=250)
    # The menu includes empty rows. Check the original row, not the filtered list index.
    for _ in range(8):
        if g.mem(0xFFCD39, 1)[0] == weapon.slot:
            break
        g.press("DOWN", hold=4, after=75)
    else:
        raise RuntimeError(f"原版武器菜单未选中 {weapon.name}，已取消攻击。")
    g.press("A", after=200)
    g.press("A", after=10)


def battle(attacker, defender, terrain, weapon=None, weather=(0, 0)):
    if not attacker.weapons:
        raise ValueError("进攻方没有主动攻击武器，请改作防守方或更换单位。")
    if weapon is None:
        weapon = attacker.weapons[0]
    if weapon not in attacker.weapons:
        raise ValueError("所选武器不属于当前进攻方。")
    for shift in (0, 5, 10, 15):    # in some frames the game ignores the last confirmation: try others
        frames = staged(attacker, defender, terrain, weapon, weather, shift)
        if frames:
            return frames
    raise RuntimeError(f"{weapon.name} 未触发战斗。请更换武器或目标。当前不支持单独的轰炸指令。")


def staged(attacker, defender, terrain, weapon, weather, shift):
    """One try of battle(): the frames, or None when no battle began."""
    frames = []
    with runner() as (g, path):
        prepare(g, attacker, defender, TERRAIN[terrain], weapon, weather, shift)
        start = g.frame()
        now = start
        while now - start < (1800 if frames else 600):
            mode = g.mem(0xFF0110, 1)
            if mode == b"\x04" and g.mem(0xFFCD04, 1) in (b"\x46", b"\x66"):
                if not frames:
                    for addr, slot, unit in [(0xFFD068, 0xFFB000, attacker),
                                             (0xFFD088, 0xFFB108, defender)]:
                        ptr = int.from_bytes(g.mem(addr, 4), "big") & 0xFFFFFF
                        if ptr != slot or g.mem(slot+2, 2) != unit.record[:2]:
                            raise RuntimeError("战斗中的单位与所选单位不符，已停止预览。")
                    if g.mem(0xFFB006 + weapon.slot, 1)[0] >= weapon.ammo:
                        raise RuntimeError(f"未确认 {weapon.name} 消耗弹药，已停止预览。")
                for _ in range(3):
                    shot = path / f"{len(frames)}.png"
                    now = g.frame()
                    g.call("screenshot", path=str(shot))
                    frames.append((now, shot))
            elif frames and now - frames[-1][0] > 12:
                if len(frames) < 12:
                    raise RuntimeError("战斗帧不足")
                # Opening a fresh PNG during uncapped play can skip dozens of game frames.
                return [(number, shot.read_bytes()) for number, shot in frames]
            now = g.frame()
    return None


def hd_units():
    """Numbers of the units with a battle picture in the art file."""
    import struct
    path = ROOT / "build" / "hd" / "art.bin"
    with path.open("rb") as file:
        if file.read(8) not in (b"ADHDART1", b"ADHDART2"):
            raise RuntimeError(f"高清图文件无效：{path}")
        count, = struct.unpack("<I", file.read(4))
        names = {file.read(36)[:24].split(b"\0")[0].decode() for _ in range(count)}
    return {int(n[1:].split("_")[0]) for n in names if n.startswith("u") and n.endswith(("_r0_0", "_r0_8"))}


def small_picture(path):
    """The size the window shows, as JPEG (a battle is 1.3 GB as it lies in memory); b"" when black."""
    import io
    from PIL import Image
    with Image.open(path) as im:
        im = im.convert("RGB").resize((1194, 672), Image.Resampling.BILINEAR)
    path.unlink(missing_ok=True)
    if im.convert("L").getextrema()[1] < 12:
        return b""
    out = io.BytesIO()
    im.save(out, "JPEG", quality=93)
    return out.getvalue()


def battle_hd(attacker, defender, terrain, weapon=None, weather=(0, 0), shift=0):
    """The same fight in the HD build: every second frame at full size, taken by an input script, so
    that no frame is lost however long a picture takes."""
    from hd_session import session
    if weapon not in attacker.weapons:
        raise ValueError("所选武器不属于当前进攻方。")
    far, out = weapon.distance, ["WAIT 700"]      # the quick start is on the map after ~600
    for base, data in ((0xFFB002, attacker.record), (0xFFB109, bytes([27 + far]) + defender.record), (0xFFB118, b"\0"),
                       (0xFFA000 + 34 * 64 + 27, bytes([TERRAIN[terrain]]) * (far + 1)), (0xFFCDAA, bytes(weather)),
                       (0xFFCD1E, bytes([27 - 23, 34 - 29])), (0xFFCD20, bytes([23, 29])), *((addr, GONE) for addr in OTHERS)):
        out += [f"WRITE_RAM8 {base + i:X} {v:X}" for i, v in enumerate(data)]
    out += [f"WAIT {60 + shift}", "PRESS A 6", "WAIT 60", "PRESS DOWN 6", "WAIT 30", "PRESS A 6", "WAIT 90"]
    for _ in range(weapon.slot):
        out += ["PRESS DOWN 6", "WAIT 24"]
    out += [f"WAIT_RAM8 FFCD39 {weapon.slot:X}", "PRESS A 6", "WAIT 60", "PRESS A 6", "WAIT_RAM8 FF0110 4", "WAIT 60"]
    for n in range(420):
        out += [f"SCREENSHOT {n}.bmp", "WAIT 2"]
    out.append("EXIT 0")
    with tempfile.TemporaryDirectory(prefix="ad-sim-") as folder:
        path = Path(folder) / "battle.input"
        path.write_text("\n".join(out) + "\n", encoding="ascii")
        with session(boot=[], env={"AD_START": "0"}, script=path) as g, ThreadPoolExecutor(6) as pool:
            start, jobs, over = time.monotonic(), {}, False
            while g.proc.poll() is None and not over:
                time.sleep(.05)
                # a picture is complete once the next one exists
                while (g.folder / f"{len(jobs) + 1}.bmp").exists():
                    jobs[len(jobs)] = pool.submit(small_picture, g.folder / f"{len(jobs)}.bmp")
                if not jobs:
                    if time.monotonic() - start > 45:
                        break
                elif len(jobs) > 60 and len(jobs) % 8 == 0:     # back on the map: the battle is over
                    over = g.mem(0xFF0110, 1) == b"\0" and g.mem(0xFFCD04, 1) not in (b"\x46", b"\x66")
            data = [(2 * n, job.result()) for n, job in jobs.items()]
    if not data and shift < 10:                         # see battle()
        return battle_hd(attacker, defender, terrain, weapon, weather, shift + 5)
    if not data:
        raise RuntimeError(f"{weapon.name} 未触发战斗。请更换武器或目标。")
    while data and not data[0][1]:                      # the black screen before it
        data.pop(0)
    data = [(n, picture) for n, picture in data if picture]
    if len(data) < 12:
        raise RuntimeError("战斗帧不足")
    return data


class Preview:
    def __init__(self, root, pool, hd=False):
        self.root = root
        self.hd = hd
        self.pool = pool
        self.frames = []
        self.timer = None
        root.title("大战略 · 高清战斗模拟器" if hd else "大战略 · 战斗模拟器（原版画面）")
        controls = ttk.Frame(root, padding=12)
        controls.pack(fill="x")
        self.inputs = []
        self.filters = []
        drawn = hd_units() if hd else None
        self.units = {unit.label: unit for unit in catalog() if drawn is None or unit.number in drawn}
        place = {unit.number: i for i, unit in enumerate(self.units.values())}
        for col, (label, choices, default) in enumerate([
                ("进攻方", self.units, place[296]), ("防守方", self.units, place[669]),
                ("地形", TERRAIN, 0), ("天气", WEATHER, 0), ("地面", GROUND, 0)]):
            caption = ttk.Label(controls, text=label)
            caption.grid(row=0, column=col, sticky="w")
            box = ttk.Combobox(controls, values=list(choices), state="readonly",
                               width=30 if col < 2 else 8)
            box.current(default)
            box.grid(row=2, column=col, padx=(0, 12))
            self.inputs.append(box)
            if col < 2:
                query = tk.StringVar()
                search = ttk.Entry(controls, textvariable=query)
                search.grid(row=1, column=col, sticky="ew", padx=(0, 12), pady=4)
                query.trace_add("write", lambda *_, q=query, b=box: self.filter_units(q.get(), b))
                self.filters.append(search)
        self.start = ttk.Button(controls, text="开始战斗", command=self.launch)
        self.start.grid(row=2, column=5)
        self.weapon = ttk.Combobox(controls, state="readonly", width=30)
        self.weapon.grid(row=3, column=0, padx=(0, 12), pady=(8, 0))
        ttk.Label(controls, text="进攻武器 · 防守方由原版自动反击").grid(
            row=3, column=1, columnspan=5, sticky="w", pady=(8, 0))
        self.inputs[0].bind("<<ComboboxSelected>>", self.update_weapons)
        self.update_weapons()
        size = (1194, 672) if hd else (640, 448)
        self.screen = tk.Canvas(root, width=size[0], height=size[1], bg="#10181b", highlightthickness=0)
        self.screen.pack()
        self.picture = self.screen.create_image(0, 0, anchor="nw")
        bar = ttk.Frame(root, padding=10)
        bar.pack(fill="x")
        self.play = ttk.Button(bar, text="播放", command=self.toggle, state="disabled")
        self.play.pack(side="left")
        self.step = ttk.Button(bar, text="下一帧", command=self.next_frame, state="disabled")
        self.step.pack(side="left")
        self.status = tk.StringVar(value=f"共 {len(self.units)} 条记录 · 在上方输入编号、名称或兵种筛选")
        ttk.Label(bar, textvariable=self.status).pack(side="right")

    def filter_units(self, query, box):
        terms = normalize(query).casefold().split()
        matches = [s for s in self.units if all(term in s.casefold() for term in terms)]
        current = box.get()
        box.configure(values=matches)
        number = terms[0] if len(terms) == 1 and len(terms[0]) == 3 and terms[0].isdigit() else ""
        exact = next((s for s, unit in self.units.items() if number and unit.number == int(number)), None)
        if exact:
            box.set(exact)
        elif current not in matches:
            box.set(matches[0] if matches else "")
        if box is self.inputs[0] and current != box.get():
            self.update_weapons()
        else:
            self.update_start()
        self.status.set(f"匹配 {len(matches)} 条记录 · 清空搜索恢复全部单位")

    def update_weapons(self, event=None):
        unit = self.units.get(self.inputs[0].get())
        self.choices = unit.weapons if unit else ()
        self.weapon.configure(values=[w.label for w in self.choices],
                              state="readonly" if self.choices else "disabled")
        if self.choices:
            self.weapon.current(0)
        else:
            self.weapon.set("无可用进攻武器" if unit else "")
        self.update_start()

    def update_start(self):
        ready = self.choices and all(box.get() for box in self.inputs)
        self.start.config(state="normal" if ready else "disabled")

    def pause(self):
        if self.timer is not None:
            self.root.after_cancel(self.timer)
            self.timer = None
        self.play.config(text="播放")

    def launch(self):
        self.pause()
        self.frames.clear()
        self.screen.itemconfig(self.picture, image="")
        self.status.set("正在初始化游戏并采集战斗…")
        for widget in [self.start, self.play, self.step, self.weapon, *self.inputs, *self.filters]:
            widget.config(state="disabled")
        a, d, terrain, weather, ground = (box.get() for box in self.inputs)
        weapon = self.choices[self.weapon.current()]
        self.status.set(f"正在采集战斗 · {weapon.name} · 距离 {weapon.distance} 格")
        self.job = self.pool.submit(battle_hd if self.hd else battle, self.units[a], self.units[d], terrain, weapon,
                                    (WEATHER[weather], GROUND[ground]))
        self.root.after(100, self.poll)

    def poll(self):
        if not self.job.done():
            self.root.after(100, self.poll)
            return
        self.start.config(state="normal")
        self.weapon.config(state="readonly")
        for box in self.inputs:
            box.config(state="readonly")
        for search in self.filters:
            search.config(state="normal")
        if self.job.exception() is not None:
            self.status.set("启动失败")
            messagebox.showerror("战斗预览", str(self.job.exception()))
            return
        self.frames = self.job.result()
        self.index = -1
        self.play.config(state="normal")
        self.step.config(state="normal")
        self.toggle()

    def next_frame(self):
        self.pause()
        self.index = (self.index + 1) % len(self.frames)
        number, data = self.frames[self.index]
        if self.hd:
            import io
            from PIL import Image, ImageTk
            self.image = ImageTk.PhotoImage(Image.open(io.BytesIO(data)))
        else:
            self.image = tk.PhotoImage(data=data, format="png").zoom(2)
        self.screen.itemconfig(self.picture, image=self.image)
        self.status.set(f"采样帧 {self.index+1} / {len(self.frames)}    游戏帧 {number}")

    def toggle(self):
        if self.timer is not None:
            self.pause()
        else:
            self.advance()

    def advance(self):
        stamp = time.monotonic()
        self.next_frame()
        if self.index == len(self.frames)-1:
            self.play.config(text="重播")
            return
        self.play.config(text="暂停")
        gap = self.frames[self.index+1][0] - self.frames[self.index][0]
        delay = gap / 60 - (time.monotonic() - stamp)
        self.timer = self.root.after(max(1, round(delay * 1000)), self.advance)


if __name__ == "__main__":
    window = tk.Tk()
    try:
        with ThreadPoolExecutor(max_workers=1) as executor:
            Preview(window, executor, "--hd" in sys.argv)
            window.mainloop()
    except (OSError, RuntimeError, tomllib.TOMLDecodeError) as exc:
        messagebox.showerror("战斗预览", str(exc))
        raise SystemExit(1)
