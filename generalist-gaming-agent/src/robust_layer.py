# v1 robustness layer (ajuarez93). Wraps the forked start-step + Qwen agent for the non-sample games only;
# the scripted sample-game solvers are not touched. Four guards, all cheap and none on the startup path:
#   (a) watchdog: the inner step runs on one worker thread; if it has not answered in WATCHDOG_S the layer
#       answers with a fallback and keeps answering fallbacks until that call returns (its late reply is dropped)
#   (b) start screen: a screen that has not changed at all since the game started gets Enter / Space / clicks
#   (c) stuck: a screen identical for STUCK_STILL_S later in the game gets the controls named in the brief
#   (d) valid replies: every reply is checked with gga.protocol.validate (the harness's own arrival check);
#       an exception, a non-Action or a reply the harness would refuse becomes a fallback
import concurrent.futures as _cf
import io as _io
import re as _re
import time as _time

import numpy as _np
from PIL import Image as _Image

from gga.protocol import Action as _Action, valid_key as _valid_key

try:
    from gga.protocol import validate as _validate
except Exception:          # an older harness without validate: replies pass unchecked
    _validate = None

WATCHDOG_S = 60.0          # longest wait for the inner step (hard limit 90 s per decision)
STILL_EPS = 0.004          # mean |diff| (0..1) of a 32x18 grey thumbnail under which two frames are the same
START_WINDOW_S = 30.0      # start-screen probes only in the first seconds of a game ...
START_STILL_S = 6.0        # ... and only when the screen has not changed since the game started, for this long
STUCK_STILL_S = 25.0       # later: a screen unchanged this long counts as stuck
PROBE_GAP_S = 2.0          # game seconds between two injected probes
PROBES_PER_FREEZE = 6      # probes per still period; then wait another STUCK_STILL_S
START_KEYS = ('Enter', 'Space', 'click', 'click_low', 'Escape')

_KEY_WORDS = [
    (r'arrow', ['ArrowRight', 'ArrowUp', 'ArrowLeft', 'ArrowDown']),
    (r'\bwasd\b', ['d', 'w', 'a', 's']),
    (r'\bspace(?:bar)?\b', ['Space']),
    (r'\benter\b|\breturn\b', ['Enter']),
    (r'\bshift\b', ['Shift']),
    (r'\bmouse\b|\bclick', ['click']),
]
_LETTER = _re.compile(r'(?<![A-Za-z0-9])([B-HJ-Z0-9])(?![A-Za-z0-9])')   # single capital letters / digits (not A, I)


def _sig(jpeg):
    """A 32x18 grey thumbnail of a JPEG frame (float32 0..1), or None if it cannot be decoded."""
    try:
        im = _Image.open(_io.BytesIO(jpeg))
        im.draft('L', (128, 72))
        return _np.asarray(im.convert('L').resize((32, 18)), dtype=_np.float32) / 255.0
    except Exception:
        return None


def control_probes(controls):
    """Probe inputs named in the brief's controls text, in order of appearance; 'click' for the mouse."""
    text = controls or ''
    low = text.lower()
    found = []
    for pat, keys in _KEY_WORDS:
        m = _re.search(pat, low)
        if m:
            found.append((m.start(), keys))
    for m in _LETTER.finditer(text):
        found.append((m.start(), [m.group(1).lower()]))
    out = []
    for _, keys in sorted(found, key=lambda t: t[0]):
        for k in keys:
            if k not in out and (k == 'click' or _valid_key(k)):
                out.append(k)
    return out or ['Space', 'ArrowRight', 'click', 'ArrowUp', 'ArrowLeft', 'Enter']


class RobustLayer:
    def __init__(self, inner):
        self.inner = inner
        self.pool = _cf.ThreadPoolExecutor(max_workers=1, thread_name_prefix='gga-inner')
        self.pending = None          # the inner call still running after a watchdog fallback
        self.stats = {'watchdog': 0, 'busy': 0, 'error': 0, 'invalid': 0, 'start': 0, 'stuck': 0}
        self.last_elapsed = float('inf')
        self._reset_state()

    # ---- per-game state ---------------------------------------------------------------------------------------
    def _reset_state(self):
        self.ref = None              # thumbnail of the screen since it last changed
        self.still_since = 0.0       # game time of that change
        self.changed = False         # has the screen changed since the game started
        self.last_probe = -1e9
        self.freeze_probes = 0
        self.probe_i = 0
        self.start_i = 0
        self.probes = None

    def reset_game(self):
        self.last_elapsed = float('inf')
        self._reset_state()
        if self.pending is None and hasattr(self.inner, 'reset_game'):
            self.inner.reset_game()  # with a call still running, the inner agent sees the new game from elapsed_s

    def __getattr__(self, name):     # last_action, thought_s, ... of the inner agent
        return getattr(self.__dict__['inner'], name)

    # ---- inputs ------------------------------------------------------------------------------------------------
    @staticmethod
    def _wh(obs):
        info = obs.info or {}
        return int(info.get('width') or 640), int(info.get('height') or 640)

    def _input(self, name, obs, why):
        w, h = self._wh(obs)
        if name == 'click':
            act = _Action('click', {'x': w // 2, 'y': h // 2})
        elif name == 'click_low':
            act = _Action('click', {'x': w // 2, 'y': int(h * 0.7)})
        else:
            act = _Action('press_key', {'key': name, 'hold_ms': 350})
        act.meta = {'robust': why}
        self.last_probe = obs.elapsed_s
        return act

    def _fallback(self, obs, why):
        self.stats[why] = self.stats.get(why, 0) + 1
        if why in ('watchdog', 'busy', 'error') and obs.elapsed_s - self.last_probe >= PROBE_GAP_S \
                and not (obs.program_left_s or 0) > 0:
            return self._next_probe(obs, why)
        return _Action('skip', {}, {'robust': why})

    def _next_probe(self, obs, why):
        if self.probes is None:
            self.probes = control_probes((obs.info or {}).get('controls'))
        name = self.probes[self.probe_i % len(self.probes)]
        self.probe_i += 1
        return self._input(name, obs, why)

    def _valid(self, act, obs):
        if not isinstance(act, _Action):
            return False
        if _validate is None:
            return True
        w, h = self._wh(obs)
        try:
            _validate(act.tool, act.params, w, h)
            return True
        except ValueError:
            return False
        except Exception:            # a checker problem is not the reply's fault
            return True

    # ---- the step ----------------------------------------------------------------------------------------------
    def step(self, obs, tools):
        la = obs.last_action or {}
        if obs.elapsed_s < self.last_elapsed - 1e-6 or (obs.elapsed_s == self.last_elapsed and not la):
            self._reset_state()
        self.last_elapsed = obs.elapsed_s

        sig = _sig(obs.image)
        if sig is not None:
            if self.ref is None:
                self.ref, self.still_since = sig, obs.elapsed_s
            elif float(_np.abs(sig - self.ref).mean()) > STILL_EPS:
                self.ref, self.still_since, self.changed, self.freeze_probes = sig, obs.elapsed_s, True, 0
        still = obs.elapsed_s - self.still_since if sig is not None else 0.0
        gap_ok = obs.elapsed_s - self.last_probe >= PROBE_GAP_S

        if self.pending is not None:          # (a) the last inner call is still running
            if not self.pending.done():
                return self._fallback(obs, 'busy')
            self.pending = None               # it finished late: its reply is dropped

        # (b) start screen: nothing has moved since the game started
        if (not self.changed and sig is not None and obs.elapsed_s <= START_WINDOW_S
                and still >= START_STILL_S and gap_ok):
            self.stats['start'] += 1
            name = START_KEYS[self.start_i % len(START_KEYS)]
            self.start_i += 1
            return self._input(name, obs, 'start')

        # (c) stuck: the screen has not changed for a long time
        if self.changed and still >= STUCK_STILL_S and gap_ok:
            if self.freeze_probes < PROBES_PER_FREEZE:
                self.freeze_probes += 1
                self.stats['stuck'] += 1
                return self._next_probe(obs, 'stuck')
            self.still_since, self.freeze_probes = obs.elapsed_s, 0   # give the agent another full period

        # the inner agent, under the watchdog
        began = _time.time()
        fut = self.pool.submit(self.inner.step, obs, tools)
        try:
            act = fut.result(timeout=WATCHDOG_S)
        except _cf.TimeoutError:
            self.pending = fut
            print(f'[robust] watchdog: inner step over {WATCHDOG_S:.0f}s at t={obs.elapsed_s:.1f}', flush=True)
            return self._fallback(obs, 'watchdog')
        except Exception as e:
            print(f'[robust] inner step raised {e!r} after {_time.time() - began:.1f}s', flush=True)
            return self._fallback(obs, 'error')
        if not self._valid(act, obs):
            return self._fallback(obs, 'invalid')       # (d)
        return act
