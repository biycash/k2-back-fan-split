# Offline test for back_fan_split.py. Runs in a separate python3 on the printer, uses the
# real extras/multi_pin.py with fake MCU pins. The running Klipper is not touched.
#   mkdir -p /tmp/bfst && copy extras/back_fan_split.py + tests/back_fan_split_test.py there
#   python3 /tmp/bfst/back_fan_split_test.py      -> last line RESULT PASS / RESULT FAIL
#   rm -rf /tmp/bfst
import os, sys, json, glob, importlib.util, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, '/usr/share/klipper/klippy')
from extras import multi_pin as MP          # real Creality/Klipper multi_pin

MOD = os.path.join(HERE, 'back_fan_split.py')
if not os.path.exists(MOD):                 # repo layout: tests/ next to extras/
    MOD = os.path.join(HERE, '..', 'extras', 'back_fan_split.py')
spec = importlib.util.spec_from_file_location('back_fan_split', MOD)
BFS = importlib.util.module_from_spec(spec)
spec.loader.exec_module(BFS)

FAILS = []
def check(name, cond, extra=''):
    print('%s %s %s' % ('ok  ' if cond else 'FAIL', name, extra))
    if not cond:
        FAILS.append(name)

# ------------------------------------------------------------------ fakes
class FakeMcu:
    def __init__(self): self.now_pt = 100.
    def estimated_print_time(self, eventtime): return self.now_pt

class FakeMcuPin:
    def __init__(self, mcu, name):
        self.mcu, self.name, self.events = mcu, name, []
    def get_mcu(self): return self.mcu
    def setup_max_duration(self, d): pass
    def setup_start_value(self, s, sd, is_static=False): pass
    def setup_cycle_time(self, c, hw=False): pass
    def set_pwm(self, t, v, cycle_time=None): self.events.append((round(t, 4), round(v, 4)))
    def set_digital(self, t, v): self.events.append((round(t, 4), v))
    def value(self): return self.events[-1][1] if self.events else 0.
    def ordered(self):
        ts = [e[0] for e in self.events]
        return all(b >= a for a, b in zip(ts, ts[1:]))

class FakePins:
    error = Exception
    def __init__(self, printer, mcu):
        self.printer, self.mcu, self.made = printer, mcu, {}
    def register_chip(self, name, chip): pass
    def setup_pin(self, ptype, desc):
        p = FakeMcuPin(self.mcu, desc)
        self.made.setdefault(desc.lstrip('!'), []).append(p)
        return p

class FakeReactor:
    def monotonic(self): return 5.
    def register_callback(self, cb, waketime=0): cb(5.)

class FakeGcode:
    def __init__(self): self.cmds, self.out = {}, []
    def register_command(self, name, fn, desc=None): self.cmds[name] = fn
    def respond_info(self, msg): self.out.append(msg)

class FakeGcmd:
    def __init__(self, **p): self.p = p
    def get(self, k, default=None): return self.p.get(k, default)
    def respond_info(self, msg): print('    >', msg)
    def error(self, msg): return Exception(msg)

class FakePrintStats:
    def __init__(self): self.starts = 0
    def note_start(self, info_path=''): self.starts += 1

class FakeVsd:
    def __init__(self): self.path = None
    def file_path(self): return self.path

class FakePrinter:
    def __init__(self):
        self.objs, self.handlers = {}, {}
        self.reactor = FakeReactor()
    def get_reactor(self): return self.reactor
    def lookup_object(self, name, default=None): return self.objs.get(name, default)
    def register_event_handler(self, ev, fn): self.handlers.setdefault(ev, []).append(fn)

class FakeConfig:
    def __init__(self, printer, name, opts):
        self.printer, self.name, self.opts = printer, name, opts
    def get_printer(self): return self.printer
    def get_name(self): return self.name
    def get(self, k, default=None):
        if k in self.opts: return self.opts[k]
        if default is None: raise Exception('missing option ' + k)
        return default
    def getlist(self, k, default=None):
        if k in self.opts: return [x.strip() for x in self.opts[k].split(',')]
        return default
    def getchoice(self, k, choices, default=None):
        return choices[self.opts.get(k, default)]

def build(state_file, unf='PB3', mode_opts=None):
    pr = FakePrinter()
    mcu = FakeMcu()
    pins = FakePins(pr, mcu)
    pr.objs['pins'] = pins
    gc = FakeGcode(); pr.objs['gcode'] = gc
    ps = FakePrintStats(); pr.objs['print_stats'] = ps
    vsd = FakeVsd(); pr.objs['virtual_sdcard'] = vsd
    for name in ('chassis_fan', 'filter_fan'):
        mp = MP.PrinterMultiPin(FakeConfig(pr, 'multi_pin ' + name, {'pins': 'PB1,PB3'}))
        pr.objs['multi_pin ' + name] = mp
        mp.setup_pin('pwm', {'pin': name, 'invert': 0})
    opts = {'unfiltered_pin': unf, 'state_file': state_file}
    opts.update(mode_opts or {})
    bfs = BFS.BackFanSplit(FakeConfig(pr, 'back_fan_split', opts))
    for fn in pr.handlers.get('klippy:connect', []): fn()
    return pr, mcu, gc, ps, vsd, bfs

def pin(pr, mpname, idx):
    return pr.objs['multi_pin ' + mpname].mcu_pins[idx]

def write_gcode(path, used, filt):
    with open(path, 'w') as f:
        f.write('G1 X1\n' * 50)
        f.write('; filament used [mm] = %s\n' % used)
        f.write('; filament used [g] = 1\n')
        if filt is not None:
            f.write('; activate_air_filtration = %s\n' % filt)
        f.write('; filament_type = PLA\n')

# ------------------------------------------------------------------ tests
tmp = os.path.join(HERE, 'work'); os.makedirs(tmp, exist_ok=True)
state = os.path.join(tmp, 'state.json')
if os.path.exists(state): os.remove(state)

try:
    print('== A: patching, default both')
    pr, mcu, gc, ps, vsd, bfs = build(state)
    check('A1 two targets', len(bfs.targets) == 2, [t['name'] for t in bfs.targets])
    check('A2 unfiltered index = PB3 -> 1', all(t['unf'] == 1 for t in bfs.targets))
    check('A3 print start hook', bfs.ps_patched)
    fan1 = pr.objs['multi_pin chassis_fan']
    fan1.set_pwm(10.0, 0.6)
    check('A4 both: PB1 0.6', pin(pr, 'chassis_fan', 0).value() == 0.6)
    check('A5 both: PB3 0.6', pin(pr, 'chassis_fan', 1).value() == 0.6)

    print('== B: crafted footers')
    cases = [
        ('B1 single ABS filtration', '1449.73', '1', True),
        ('B2 single PLA no filtration', '1449.73', '0', False),
        ('B3 multi, filtration only on unused', '0.00, 120.5, 33.0', '1,0,0', False),
        ('B4 multi, filtration on a used one', '0.00, 120.5, 33.0', '0,0,1', True),
        ('B5 multi, two used one filtered', '5.0, 7.0', '1,0', True),
        ('B6 no filtration line', '100', None, None),
        ('B7 CRLF + spaces', '0.00 ,  12.5\r', ' 0 , 1\r', True),
    ]
    for name, used, filt, want in cases:
        p = os.path.join(tmp, name.split()[0] + '.gcode')
        write_gcode(p, used, filt)
        got, info = BFS.parse_gcode_footer(p)
        check(name, got == want, '%r %s' % (got, info))

    print('== C: print start -> filtered, unfiltered pin forced off and ordered')
    p = os.path.join(tmp, 'B1.gcode')
    vsd.path = p
    mcu.now_pt = 9.0                     # mode-change event would be before the last caller event
    ps.note_start()
    check('C1 mode filtered', bfs.mode == 'filtered', bfs.reason)
    check('C2 PB3 off after mode change', pin(pr, 'chassis_fan', 1).value() == 0.)
    check('C3 PB1 unchanged 0.6', pin(pr, 'chassis_fan', 0).value() == 0.6)
    check('C4 PB3 events ordered (pushed behind 10.0)', pin(pr, 'chassis_fan', 1).ordered(),
          pin(pr, 'chassis_fan', 1).events)
    fan1.set_pwm(10.15, 1.0)             # caller event too close to the inserted one (10.1) on PB3
    check('C5 filtered: PB1 1.0', pin(pr, 'chassis_fan', 0).value() == 1.0)
    check('C6 filtered: PB3 stays 0', pin(pr, 'chassis_fan', 1).value() == 0.)
    check('C7 PB3 still ordered', pin(pr, 'chassis_fan', 1).ordered(), pin(pr, 'chassis_fan', 1).events)
    check('C8 PB1 caller time untouched', pin(pr, 'chassis_fan', 0).events[-1][0] == 10.15,
          pin(pr, 'chassis_fan', 0).events)
    check('C8b PB3 pushed to >= 10.2', pin(pr, 'chassis_fan', 1).events[-1][0] >= 10.2,
          pin(pr, 'chassis_fan', 1).events)
    tf = pr.objs['multi_pin filter_fan']
    tf.set_pwm(11.0, 1.0)
    check('C9 thermostat filtered: PB1 1.0 PB3 0', pin(pr, 'filter_fan', 0).value() == 1.0
          and pin(pr, 'filter_fan', 1).value() == 0.)
    check('C10 console message', any('mode filtered' in m for m in gc.out), gc.out[-1:])
    check('C11 state saved', json.load(open(state)).get('mode') == 'filtered')

    print('== D: restart keeps the mode')
    pr2, mcu2, gc2, ps2, vsd2, bfs2 = build(state)
    check('D1 restored filtered', bfs2.mode == 'filtered', bfs2.reason)
    pr2.objs['multi_pin chassis_fan'].set_pwm(3.0, 0.4)
    check('D2 restored: PB3 held 0', pin(pr2, 'chassis_fan', 1).value() == 0. and pin(pr2, 'chassis_fan', 0).value() == 0.4)

    print('== E: next print without filtration -> both, PB3 gets current value back')
    vsd.path = os.path.join(tmp, 'B3.gcode')
    mcu.now_pt = 20.0
    ps.note_start()
    check('E1 mode both', bfs.mode == 'both', bfs.reason)
    check('E2 PB3 restored to 1.0', pin(pr, 'chassis_fan', 1).value() == 1.0)
    check('E3 thermostat PB3 restored to 1.0', pin(pr, 'filter_fan', 1).value() == 1.0)
    vsd.path = os.path.join(tmp, 'B6.gcode')
    ps.note_start()
    check('E4 file without info -> both', bfs.mode == 'both', bfs.reason)

    print('== F: manual commands')
    bfs.cmd_BACK_FAN_MODE(FakeGcmd(MODE='filtered'))
    check('F1 manual filtered', bfs.mode == 'filtered' and pin(pr, 'chassis_fan', 1).value() == 0.)
    bfs.cmd_BACK_FAN_MODE(FakeGcmd(MODE='BOTH'))
    check('F2 manual both', bfs.mode == 'both' and pin(pr, 'chassis_fan', 1).value() == 1.0)
    vsd.path = os.path.join(tmp, 'B4.gcode')
    bfs.cmd_BACK_FAN_MODE(FakeGcmd(MODE='auto'))
    check('F3 auto from current file -> filtered', bfs.mode == 'filtered')
    try:
        bfs.cmd_BACK_FAN_MODE(FakeGcmd(MODE='x')); check('F4 bad mode rejected', False)
    except Exception:
        check('F4 bad mode rejected', True)
    bfs.cmd_BACK_FAN_STATUS(FakeGcmd())
    st = bfs.get_status(0)
    check('F5 get_status', st['mode'] == 'filtered' and st['patched'] and st['unfiltered_pin'] == 'PB3')
    for t in ('chassis_fan', 'filter_fan'):
        for i in (0, 1):
            check('F6 ordered %s[%d]' % (t, i), pin(pr, t, i).ordered())

    print('== G: other unfiltered pin + wrong pin name')
    if os.path.exists(state): os.remove(state)
    prg, _, _, _, _, bfsg = build(state, unf='PB1')
    check('G1 PB1 -> index 0', all(t['unf'] == 0 for t in bfsg.targets))
    if os.path.exists(state): os.remove(state)
    prw, _, _, _, _, bfsw = build(state, unf='PB9')
    check('G2 unknown pin: nothing patched, no crash', bfsw.targets == [])
    prw.objs['multi_pin chassis_fan'].set_pwm(1.0, 0.5)
    check('G3 unknown pin: stock behaviour', pin(prw, 'chassis_fan', 1).value() == 0.5)

    print('== H: real gcode files on this printer')
    files = sorted(glob.glob('/mnt/UDISK/printer_data/gcodes/*.gcode'), key=os.path.getmtime)[-15:]
    for f in files:
        try:
            got, info = BFS.parse_gcode_footer(f)
            print('    %-9s %s | %s' % ({True: 'FILTERED', False: 'both', None: 'no-info'}[got],
                                        os.path.basename(f)[:60], info))
        except Exception as e:
            check('H read %s' % os.path.basename(f), False, repr(e))
    abs_files = [f for f in files if '_ABS_' in os.path.basename(f)]
    if abs_files:
        got, info = BFS.parse_gcode_footer(abs_files[-1])
        check('H1 latest ABS file -> filtered', got is True, info)
except Exception:
    traceback.print_exc()
    FAILS.append('exception')

print('RESULT %s' % ('PASS' if not FAILS else 'FAIL ' + ', '.join(FAILS)))
