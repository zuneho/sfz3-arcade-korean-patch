"""Zero 3 를 창 없이 류로 끝까지 진행해 라이벌·엔딩 화면을 저장한다.

usage: playthrough.py CORE_DLL CONTENT SYSTEM_DIR SAVE_DIR OUTDIR FRAMES
FRAMES 는 52000 정도. 내 체력 고정·상대 체력 0 (CPS-2 RAM), 보스를 두 번 눕히면 입력을 멈춘다.
대전이 아닌 화면은 바뀔 때마다, 대전 화면은 드문드문 PNG 로 남긴다.
"""
import ctypes as C, os, sys
from ctypes import c_void_p, c_char_p, c_uint, c_size_t, c_bool, c_int, c_float, c_double, POINTER, Structure, CFUNCTYPE
from PIL import Image

core_path, content, sysdir, savedir, outdir, total_s = sys.argv[1:7]
presses = [(600,2,5),(700,3,5),(860,8,5),(1000,8,5),(1150,8,5)]
os.makedirs(outdir, exist_ok=True)
os.add_dll_directory(os.path.dirname(core_path))
lib = C.CDLL(core_path)

class GameInfo(Structure):
    _fields_ = [('path', c_char_p), ('data', c_void_p), ('size', c_size_t), ('meta', c_char_p)]
class SysInfo(Structure):
    _fields_ = [('library_name', c_char_p), ('library_version', c_char_p), ('valid_extensions', c_char_p), ('need_fullpath', c_bool), ('block_extract', c_bool)]
class Geometry(Structure):
    _fields_ = [('base_width', c_uint), ('base_height', c_uint), ('max_width', c_uint), ('max_height', c_uint), ('aspect_ratio', c_float)]
class Timing(Structure):
    _fields_ = [('fps', c_double), ('sample_rate', c_double)]
class AvInfo(Structure):
    _fields_ = [('geometry', Geometry), ('timing', Timing)]
class Variable(Structure):
    _fields_ = [('key', c_char_p), ('value', c_char_p)]
class LogCb(Structure):
    _fields_ = [('log', c_void_p)]

ENV = CFUNCTYPE(c_bool, c_uint, c_void_p)
VIDEO = CFUNCTYPE(None, c_void_p, c_uint, c_uint, c_size_t)
ASAMPLE = CFUNCTYPE(None, C.c_int16, C.c_int16)
ABATCH = CFUNCTYPE(c_size_t, c_void_p, c_size_t)
IPOLL = CFUNCTYPE(None)
ISTATE = CFUNCTYPE(C.c_int16, c_uint, c_uint, c_uint, c_uint)
LOGFN = CFUNCTYPE(None, c_int, c_char_p)

keep = []
state = {'fmt': 0, 'frame': 0, 'last': None, 'shot': 0}
sys_b = sysdir.encode(); save_b = savedir.encode()
msgs = []

@LOGFN
def logfn(level, msg):
    try: msgs.append(msg.decode('utf-8', 'ignore').strip())
    except Exception: pass

@ENV
def env(cmd, data):
    c = cmd & 0xFFFF
    if c == 9 or c == 30:   # system dir / content dir
        C.cast(data, POINTER(c_char_p))[0] = sys_b; return True
    if c == 31:             # save dir
        C.cast(data, POINTER(c_char_p))[0] = save_b; return True
    if c == 10:             # pixel format
        state['fmt'] = C.cast(data, POINTER(c_int))[0]; return True
    if c == 3:  C.cast(data, POINTER(c_bool))[0] = True; return True
    if c == 17: C.cast(data, POINTER(c_bool))[0] = False; return True
    if c == 27:
        C.cast(data, POINTER(LogCb))[0].log = C.cast(logfn, c_void_p).value; return True
    if c == 15: return False   # GET_VARIABLE -> defaults
    if c in (8, 11, 12, 13, 16, 18, 21, 22, 32, 35, 36, 37, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67, 68): return True if c in (8, 11, 16, 18, 32, 35, 37) else False
    return False

@VIDEO
def video(data, w, h, pitch):
    if not data: return
    fmt = state['fmt']
    buf = C.string_at(data, pitch * h)
    if fmt == 1:   # XRGB8888
        im = Image.frombuffer('RGBA', (pitch // 4, h), buf, 'raw', 'BGRA', 0, 1).crop((0, 0, w, h)).convert('RGB')
    elif fmt == 2: # RGB565
        im = Image.frombuffer('RGB', (pitch // 2, h), buf, 'raw', 'BGR;16', 0, 1).crop((0, 0, w, h))
    else:          # 0RGB1555
        im = Image.frombuffer('RGB', (pitch // 2, h), buf, 'raw', 'BGR;15', 0, 1).crop((0, 0, w, h))
    state['last'] = im

@ASAMPLE
def asample(l, r): pass
@ABATCH
def abatch(d, n): return n
@IPOLL
def ipoll(): pass
@ISTATE
def istate(port, dev, idx, id_):
    if port != 0 or dev != 1: return 0
    f = state['frame']
    for pf, b, ln in presses:
        if b == id_ and pf <= f < pf + ln: return 1
    if f < 1500: return 0
    if state.get('quiet'): return 0
    if state.get('fight'):
        if id_ in (0, 1, 8, 9, 10, 11): return 1 if ((f // 3) + id_) % 4 == 0 else 0
        if id_ == 7: return 1 if (f // 60) % 5 != 0 else 0
        if id_ == 6: return 1 if (f // 60) % 5 == 0 else 0
        return 0
    return 1 if id_ in (8, 3) and f % 150 < 4 else 0
lib.retro_set_environment(env)
lib.retro_set_video_refresh(video); lib.retro_set_audio_sample(asample); lib.retro_set_audio_sample_batch(abatch)
lib.retro_set_input_poll(ipoll); lib.retro_set_input_state(istate)
lib.retro_init()
si = SysInfo(); lib.retro_get_system_info(C.byref(si))
print('core:', si.library_name, si.library_version)
gi = GameInfo(content.encode(), None, 0, None)
ok = lib.retro_load_game(C.byref(gi))
print('load_game:', ok)
if not ok:
    print('\n'.join(msgs[-15:])); sys.exit(1)
av = AvInfo(); lib.retro_get_system_av_info(C.byref(av)); print('av:', av.geometry.base_width, av.geometry.base_height, av.timing.fps)
from PIL import ImageChops, ImageStat
lib.retro_get_memory_data.restype = c_void_p
lib.retro_get_memory_size.restype = c_size_t
total = int(total_s); last_t = None; changed = -999; saved = None; ram = None; fights = 0
def rd(a): return ram[(a - 0xFF0000) ^ 1]
def wr(a, v): ram[(a - 0xFF0000) ^ 1] = v
log = open(os.path.join(outdir, 'log.txt'), 'w')
for f in range(1, total + 1):
    state['frame'] = f
    lib.retro_run()
    if ram is None:
        p = lib.retro_get_memory_data(2)
        if p: ram = (C.c_ubyte * lib.retro_get_memory_size(2)).from_address(p)
    if f < 1500 or ram is None: continue
    t = rd(0xFF8109)
    if last_t is not None and t != last_t and abs(t - last_t) <= 2: changed = f
    last_t = t
    fight = f - changed < 100
    if fight and not state.get('fight'):
        fights += 1
        print('fight', fights, 'frame', f, 'p2', rd(0xFF8902), file=log, flush=True)
    state['fight'] = fight
    if fight:
        if rd(0xFF8450) != 0xFF: wr(0xFF8450, 0); wr(0xFF8451, 0x90)
        if rd(0xFF8850) != 0xFF and rd(0xFF8851) > 1: wr(0xFF8850, 0); wr(0xFF8851, 1); wr(0xFF8852, 0); wr(0xFF8853, 1)
    dead = rd(0xFF8850) == 0xFF
    if dead and not state.get('dead') and rd(0xFF8902) == 10:
        state['bossko'] = state.get('bossko', 0) + 1
        print('boss ko', state['bossko'], f, file=log, flush=True)
        if state['bossko'] >= 2: state['quiet'] = True
    state['dead'] = dead
    if f % (900 if fight else 24) == 0 and state['last'] is not None:
        cur = state['last'].resize((96, 56)).convert('L')
        if fight or saved is None or ImageStat.Stat(ImageChops.difference(cur, saved)).mean[0] > 2.5:
            state['last'].save(os.path.join(outdir, 'f%06d%s.png' % (f, 'F' if fight else '')))
            saved = cur
print('end', total, 'fights', fights, file=log)
