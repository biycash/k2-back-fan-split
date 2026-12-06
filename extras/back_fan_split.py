# back_fan_split.py - K2 Pro rear "back fan": filtered / unfiltered outlet split
#
# Stock printer.cfg drives the two rear exhaust fans (pins PB1 and PB3) through
# one multi_pin, so the filtered and the unfiltered outlet always run together:
#   [multi_pin chassis_fan] pins: PB1,PB3  -> [output_pin fan1] (menu "back fan", M106 P1)
#   [multi_pin filter_fan]  pins: PB1,PB3  -> [temperature_fan chamber_fan] (M141 <= 40 C thermostat)
#
# This module wraps those multi_pin objects (no stock file or section is changed):
#   mode "both"     : every pin gets the requested value (stock behaviour)
#   mode "filtered" : the unfiltered pin is held at 0, the filtered pin gets the value
#
# The mode is chosen at every print start / resume (print_stats.note_start) from the
# slicer footer of the gcode file (Creality Print / Orca):
#   ; filament used [mm] = 0.00, 120.5, 33.1
#   ; activate_air_filtration = 1,0,0
# -> "filtered" if ANY filament with usage > 0 has activate_air_filtration = 1,
#    otherwise "both". A file without these lines -> "both".
# The mode stays after the print ends (post-print exhaust of ABS fumes goes through
# the filter) until the next print start. It is stored in state_file across restarts.
#
# Config (printer_data/config/back_fan_split.cfg, included from printer.cfg):
#   [back_fan_split]
#   unfiltered_pin: PB3                  # pin name as written in the multi_pin pins lists
#   multi_pins: chassis_fan, filter_fan  # multi_pin sections to wrap
#   default_mode: both                   # before the first decision
#
# G-code:
#   BACK_FAN_MODE MODE=BOTH|FILTERED|AUTO  manual mode (AUTO = decide again from the
#                                          current / last print file); a manual mode
#                                          lasts until the next print start or resume
#   BACK_FAN_STATUS
#
# Pin timing: each real MCU pin keeps its own event queue. The extra events this module
# sends on a mode change are kept >= 0.1 s after the previous event of that pin, and later
# caller events on that pin are pushed behind it, so events never go out of order.
import json, logging, os, re

PIN_MIN_TIME = 0.100
TAIL_SIZES = (262144, 2097152)
USED_RE = re.compile(r'^; filament used \[mm\] = (.*)$', re.M)
FILT_RE = re.compile(r'^; activate_air_filtration = (.*)$', re.M)
MODES = {'both': 'both', 'filtered': 'filtered'}


def parse_gcode_footer(path):
    """Return (filtered, info). filtered is None when the file has no slicer info."""
    used = filt = None
    with open(path, 'rb') as f:
        f.seek(0, os.SEEK_END)
        size = f.tell()
        for tail in TAIL_SIZES:
            f.seek(max(0, size - tail))
            data = f.read().decode('utf-8', 'ignore')
            mu = USED_RE.findall(data)
            mf = FILT_RE.findall(data)
            if mu and mf:
                used, filt = mu[-1], mf[-1]
                break
            if tail >= size:
                break
    if used is None:
        return None, 'no filament/filtration lines in file'
    amounts = []
    for x in used.split(','):
        x = x.strip()
        if x:
            try:
                amounts.append(float(x))
            except ValueError:
                amounts.append(0.)
    flags = [x.strip().lower() for x in filt.split(',')]
    used_idx = [i for i, a in enumerate(amounts) if a > 0.]
    hits = [i + 1 for i in used_idx
            if i < len(flags) and flags[i] in ('1', 'true')]
    info = 'used filaments %s, air filtration on: %s' % (
        [i + 1 for i in used_idx], hits if hits else 'none')
    return bool(hits), info


class BackFanSplit:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.unf_name = config.get('unfiltered_pin').strip()
        self.mp_names = [n.strip() for n in
                         config.getlist('multi_pins', ('chassis_fan', 'filter_fan'))
                         if n.strip()]
        self.default_mode = config.getchoice('default_mode', MODES, 'both')
        self.state_file = config.get(
            'state_file', '/mnt/UDISK/printer_data/back_fan_split_state.json')
        self.mode = self.default_mode
        self.reason = 'default'
        self.file = ''
        self._load_state()
        self.targets = []
        self.ps_patched = False
        self.gcode = self.printer.lookup_object('gcode')
        self.gcode.register_command('BACK_FAN_MODE', self.cmd_BACK_FAN_MODE,
                                    desc=self.cmd_BACK_FAN_MODE_help)
        self.gcode.register_command('BACK_FAN_STATUS', self.cmd_BACK_FAN_STATUS,
                                    desc=self.cmd_BACK_FAN_STATUS_help)
        self.printer.register_event_handler('klippy:connect', self._handle_connect)

    # ---------------------------------------------------------------- state
    def _load_state(self):
        try:
            with open(self.state_file, 'r') as f:
                st = json.load(f)
            if st.get('mode') in MODES:
                self.mode = st['mode']
                self.reason = 'restored: ' + str(st.get('reason', ''))
                self.file = str(st.get('file', ''))
        except Exception:
            pass

    def _save_state(self):
        try:
            tmp = self.state_file + '.tmp'
            with open(tmp, 'w') as f:
                json.dump({'mode': self.mode, 'reason': self.reason,
                           'file': self.file}, f)
            os.rename(tmp, self.state_file)
        except Exception:
            logging.exception('back_fan_split: cannot save state')

    # ---------------------------------------------------------------- patching
    def _handle_connect(self):
        for name in self.mp_names:
            self._wrap_multi_pin(name)
        self._wrap_print_stats()
        logging.info('back_fan_split: mode=%s (%s) targets=%s print_start_hook=%s',
                     self.mode, self.reason,
                     ['%s[%d]' % (t['name'], t['unf']) for t in self.targets],
                     self.ps_patched)

    def _wrap_multi_pin(self, name):
        mp = self.printer.lookup_object('multi_pin ' + name, None)
        if mp is None or getattr(mp, '_back_fan_split', False):
            logging.warning('back_fan_split: multi_pin %s missing or already wrapped', name)
            return
        pin_list = getattr(mp, 'pin_list', None)
        mcu_pins = getattr(mp, 'mcu_pins', None)
        if not pin_list or not mcu_pins or len(pin_list) != len(mcu_pins) \
                or len(pin_list) < 2:
            logging.warning('back_fan_split: multi_pin %s not patchable (pins %r)',
                            name, pin_list)
            return
        names = [p.strip().lstrip('!^~').strip() for p in pin_list]
        if self.unf_name not in names:
            logging.warning('back_fan_split: %s not in multi_pin %s pins %r',
                            self.unf_name, name, names)
            return
        t = {'name': name, 'mp': mp, 'unf': names.index(self.unf_name),
             'pins': names, 'value': 0., 'cycle': None,
             'digital': getattr(mp, 'pin_type', 'pwm') == 'digital_out',
             'last': [0.] * len(mcu_pins)}

        def set_pwm(print_time, value, cycle_time=None, t=t):
            t['value'] = value
            t['cycle'] = cycle_time
            for i, p in enumerate(t['mp'].mcu_pins):
                p.set_pwm(self._slot(t, i, print_time), self._pin_value(t, i), cycle_time)

        def set_digital(print_time, value, t=t):
            t['value'] = value
            for i, p in enumerate(t['mp'].mcu_pins):
                p.set_digital(self._slot(t, i, print_time), self._pin_value(t, i))

        mp.set_pwm = set_pwm
        mp.set_digital = set_digital
        mp._back_fan_split = True
        self.targets.append(t)

    def _wrap_print_stats(self):
        ps = self.printer.lookup_object('print_stats', None)
        if ps is None or not hasattr(ps, 'note_start'):
            logging.warning('back_fan_split: print_stats.note_start not found, no auto mode')
            return
        orig = ps.note_start

        def note_start(*args, **kwargs):
            ret = orig(*args, **kwargs)
            try:
                self.reactor.register_callback(self._auto_decide)
            except Exception:
                logging.exception('back_fan_split: cannot schedule decision')
            return ret
        ps.note_start = note_start
        self.ps_patched = True

    # ---------------------------------------------------------------- pins
    def _pin_value(self, t, i):
        if i == t['unf'] and self.mode == 'filtered':
            return 0.
        return t['value']

    def _slot(self, t, i, print_time):
        last = t['last'][i]
        if last and print_time < last + PIN_MIN_TIME:
            print_time = last + PIN_MIN_TIME
        t['last'][i] = print_time
        return print_time

    def _apply(self):
        now = self.reactor.monotonic()
        for t in self.targets:
            i = t['unf']
            p = t['mp'].mcu_pins[i]
            pt = self._slot(t, i, p.get_mcu().estimated_print_time(now) + PIN_MIN_TIME)
            v = self._pin_value(t, i)
            if t['digital']:
                p.set_digital(pt, v)
            else:
                p.set_pwm(pt, v, t['cycle'])

    # ---------------------------------------------------------------- mode
    def _set_mode(self, mode, reason, path=None):
        changed = mode != self.mode
        self.mode = mode
        self.reason = reason
        if path is not None:
            self.file = path
        self._save_state()
        if changed:
            self._apply()
        msg = 'back_fan_split: mode %s (%s)' % (mode, reason)
        logging.info(msg)
        try:
            self.gcode.respond_info(msg)
        except Exception:
            pass

    def _current_file(self):
        vsd = self.printer.lookup_object('virtual_sdcard', None)
        path = None
        if vsd is not None:
            try:
                path = vsd.file_path()
            except Exception:
                path = None
        return path

    def _decide(self, path):
        try:
            filtered, info = parse_gcode_footer(path)
        except Exception as e:
            filtered, info = None, 'cannot read file: %s' % (e,)
        mode = 'filtered' if filtered else 'both'
        self._set_mode(mode, 'auto: %s - %s' % (os.path.basename(path), info), path)

    def _auto_decide(self, eventtime=None):
        path = self._current_file()
        if not path:
            logging.info('back_fan_split: print start without file, mode unchanged')
            return
        self._decide(path)

    # ---------------------------------------------------------------- gcode
    cmd_BACK_FAN_MODE_help = 'Back fan outlets: BOTH, FILTERED (unfiltered fan held off) or AUTO'

    def cmd_BACK_FAN_MODE(self, gcmd):
        mode = gcmd.get('MODE').strip().lower()
        if mode == 'auto':
            path = self._current_file() or self.file
            if not path or not os.path.exists(path):
                raise gcmd.error('back_fan_split: no print file to decide from')
            self._decide(path)
            return
        if mode not in MODES:
            raise gcmd.error('MODE must be BOTH, FILTERED or AUTO')
        self._set_mode(mode, 'manual')

    cmd_BACK_FAN_STATUS_help = 'Show back fan split status'

    def cmd_BACK_FAN_STATUS(self, gcmd):
        tg = ', '.join('%s: %s off-in-filtered, value %.2f' % (
            t['name'], t['pins'][t['unf']], t['value']) for t in self.targets)
        gcmd.respond_info(
            'back_fan_split: patched=%s print_start_hook=%s mode=%s unfiltered_pin=%s'
            ' | %s | reason: %s' % (bool(self.targets), self.ps_patched, self.mode,
                                   self.unf_name, tg or 'none', self.reason))

    def get_status(self, eventtime):
        return {'mode': self.mode, 'reason': self.reason,
                'unfiltered_pin': self.unf_name, 'patched': bool(self.targets),
                'print_start_hook': self.ps_patched}


def load_config(config):
    return BackFanSplit(config)
