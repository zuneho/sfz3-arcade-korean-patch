"""Minimal libretro host: runs a core headless and saves frames as PNG.
usage: lrhost.py CORE_DLL CONTENT SYSTEM_DIR SAVE_DIR OUTDIR FRAMES(comma) [PRESS=frame:button:len,...]
"""
import ctypes as C, os, sys
from ctypes import c_void_p, c_char_p, c_uint, c_size_t, c_bool, c_int, c_float, c_double, POINTER, Structure, CFUNCTYPE
from PIL import Image

core_path, content, sysdir, savedir, outdir, frames_s = sys.argv[1:7]
presses = []
if len(sys.argv) > 7:
    for t in sys.argv[7].split(','):
        f, b, ln = t.split(':'); presses.append((int(f), int(b), int(ln)))
want = sorted(int(x) for x in frames_s.split(','))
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
    bs = os.environ.get('BOT_START')
    if bs:
        bs = int(bs)
        if f >= bs:
            if id_ == 3: return 1 if (f - bs) % 400 < 8 else 0
            if id_ in (0, 1, 8, 9, 10, 11): return 1 if ((f // 2) + id_) % 3 == 0 else 0
            if id_ == 7: return 1 if (f // 90) % 4 != 0 else 0
            if id_ == 5: return 1 if (f // 130) % 5 == 0 else 0
            if id_ == 4: return 1 if (f // 170) % 7 == 0 else 0
            if id_ == 6: return 1 if (f // 210) % 9 == 0 else 0
    for pf, b, ln in presses:
        if b == id_ and pf <= f < pf + ln: return 1
    return 0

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
total = want[-1]
for f in range(1, total + 1):
    state['frame'] = f
    lib.retro_run()
    if f in want and state['last'] is not None:
        state['last'].save(os.path.join(outdir, 'f%05d.png' % f))
        if os.environ.get('DUMPRAM'):
            lib.retro_get_memory_data.restype = c_void_p
            lib.retro_get_memory_size.restype = c_size_t
            for mid in (2,):
                p = lib.retro_get_memory_data(mid); n = lib.retro_get_memory_size(mid)
                if p and n: open(os.path.join(outdir, 'ram%05d_%d.bin' % (f, mid)), 'wb').write(C.string_at(p, n))
lib.retro_unload_game(); lib.retro_deinit()
print('done; last log lines:'); print('\n'.join(msgs[-6:]))
