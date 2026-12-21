# v2 robustness layer (ajuarez93). Wraps the forked start-step + Qwen agent for the non-sample games only.
#
# Changes from v1 (see README "v2"):
#   - REMOVED the start-screen probes (v1 guard b). The upstream start step already plays menu candidates for the
#     first 15 s and whenever the coach reads a menu; v1 pressed Enter / Space / clicks / Escape on top of it,
#     interleaved with the start step's own candidates, and Escape can pause a game.
#   - REMOVED the stuck probes (v1 guard c). Upstream already has a frozen-screen unstick (UNSTICK_AFTER = 6 frozen
#     replies, only when the coach reads a menu or after 60 frozen replies). v1 pressed keys after 25 s of a still
#     screen, which is normal in turn-based and puzzle games while the coach plans (turn mode), and its probes cut
#     into running programs (commit windows).
#   - Watchdog 60 s -> 75 s, and it only answers skip (no key probes). It exists for a truly hung call; upstream
#     calls have their own timeouts, so in a healthy run it should never fire.
#   - Valid replies (v1 guard d) kept: an exception, a non-Action or a reply the harness would refuse becomes skip.
#   - NEW, behind ESCAPE_MEMORY: remember the input that took the game off a still menu / game-over screen (an
#     input the start step chose), and replay it when the same still screen comes back
#     in the same game, at most ESC_MAX_TRIES times per still period.
#     r2 (after the diagnostic run): learn only from the start step's menu inputs (not from upstream's unstick),
#     never replay while upstream waits in turn mode, commits a program or runs a controller, match eps 0.003.
# Nothing in the layer runs at startup or touches the GPU.
import concurrent.futures as _cf
import io as _io
import time as _time

import numpy as _np
from PIL import Image as _Image

from gga.protocol import Action as _Action

try:
    from gga.protocol import validate as _validate
except Exception:          # an older harness without validate: replies pass unchecked
    _validate = None

WATCHDOG_S = 75.0          # longest wait for the inner step (hard limit 90 s per decision)
STILL_EPS = 0.004          # mean |diff| (0..1) of a 32x18 grey thumbnail under which two frames are the same

ESCAPE_MEMORY = True       # the notebook cell may set this to False (v2 without the escape memory)
ESC_STILL_S = 2.0          # a screen still this long counts as a waiting screen (learn / replay)
ESC_LEARN_DELTA = 0.08     # an input followed by at least this much change left the screen ...
ESC_LEARN_WINDOW_S = 2.0   # ... within this many game seconds
ESC_MATCH_EPS = 0.003      # a still screen this close to a remembered one is the same screen (r1: 0.006)
ESC_BLOCK_MODES = ('turn', 'turn-wait', 'commit', 'ctl')   # upstream modes in which no replay is played
ESC_MAX_TRIES = 2          # replays per still period; then the inner agent plays on
ESC_GAP_S = 3.0            # game seconds between two replays
ESC_MAX_ENTRIES = 8        # remembered screens per game
ESC_TOOLS = ('click', 'press_key', 'sequence')


def _sig(jpeg):
    """A 32x18 grey thumbnail of a JPEG frame (float32 0..1), or None if it cannot be decoded."""
    try:
        im = _Image.open(_io.BytesIO(jpeg))
        im.draft('L', (128, 72))
        return _np.asarray(im.convert('L').resize((32, 18)), dtype=_np.float32) / 255.0
    except Exception:
        return None


def _dist(a, b):
    return float(_np.abs(a - b).mean())


class RobustLayer:
    def __init__(self, inner):
        self.inner = inner
        self.pool = _cf.ThreadPoolExecutor(max_workers=1, thread_name_prefix='gga-inner')
        self.pending = None          # the inner call still running after a watchdog fallback
        self.stats = {}
        self.games = 0
        self.last_elapsed = float('inf')
        self._reset_state()

    # ---- per-game state ---------------------------------------------------------------------------------------
    def _reset_state(self):
        if getattr(self, 'ref', None) is not None:     # a game was played: log what fired in it
            print(f'[robust] game {self.games} summary: {self.game_stats}', flush=True)
        if getattr(self, 'ref', None) is not None or self.games == 0:
            self.games += 1
        self.game_stats = {}
        self.ref = None              # thumbnail of the screen since it last changed
        self.still_since = 0.0       # game time of that change
        self.memory = []             # [(thumbnail, tool, params)] inputs that left a waiting screen
        self.learn = None            # (thumbnail before, tool, params, t) of the last candidate input
        self.tries = 0               # replays in the current still period
        self.last_replay = -1e9

    def _count(self, why):
        self.stats[why] = self.stats.get(why, 0) + 1
        self.game_stats[why] = self.game_stats.get(why, 0) + 1

    def reset_game(self):
        self.last_elapsed = float('inf')
        self._reset_state()
        if self.pending is None and hasattr(self.inner, 'reset_game'):
            self.inner.reset_game()  # with a call still running, the inner agent sees the new game from elapsed_s

    def __getattr__(self, name):     # last_action, thought_s, ... of the inner agent
        return getattr(self.__dict__['inner'], name)

    # ---- helpers -----------------------------------------------------------------------------------------------
    @staticmethod
    def _wh(obs):
        info = obs.info or {}
        return int(info.get('width') or 640), int(info.get('height') or 640)

    def _skip(self, why):
        self._count(why)
        return _Action('skip', {}, {'robust': why})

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

    def _waiting_source(self):
        """Did the inner agent's last reply come from the start step's menu candidates?
        (v2e r2: upstream's unstick no longer counts. In the diagnostic run it fired on a still turn-based board,
        so a centre click was learned on the board and replayed while the agent waited for its coach.)"""
        return 'menu' if getattr(self.inner, 'on_menu', False) else None

    def _inner_busy_mode(self):
        """Upstream is deliberately still: waiting for the coach in turn mode, committing a program, or running a
        controller. A still screen then is not a waiting screen."""
        return getattr(getattr(self.inner, 'gemma', None), 'mode', '') in ESC_BLOCK_MODES

    # ---- escape memory -----------------------------------------------------------------------------------------
    def _learn_step(self, sig, el):
        if self.learn is None or sig is None:
            return
        before, tool, params, t = self.learn
        if el - t > ESC_LEARN_WINDOW_S:
            self.learn = None
            return
        if _dist(sig, before) >= ESC_LEARN_DELTA:
            self.learn = None
            for i, (thumb, _, _) in enumerate(self.memory):
                if _dist(thumb, before) < ESC_MATCH_EPS:
                    self.memory[i] = (thumb, tool, params)
                    break
            else:
                if len(self.memory) < ESC_MAX_ENTRIES:
                    self.memory.append((before, tool, params))
            self._count('escape_learned')

    def _replay(self, sig, el, still, obs):
        if (not ESCAPE_MEMORY or sig is None or not self.memory or still < ESC_STILL_S
                or self.tries >= ESC_MAX_TRIES or el - self.last_replay < ESC_GAP_S
                or (obs.program_left_s or 0) > 0 or self._inner_busy_mode()):
            return None
        best = min(self.memory, key=lambda m: _dist(sig, m[0]))
        if _dist(sig, best[0]) >= ESC_MATCH_EPS:
            return None
        self.tries += 1
        self.last_replay = el
        self._count('escape_replay')
        print(f'[robust] escape replay at t={el:.1f}: {best[1]} {best[2]}', flush=True)
        return _Action(best[1], dict(best[2]), {'robust': 'escape_replay'})

    # ---- the step ----------------------------------------------------------------------------------------------
    def step(self, obs, tools):
        la = obs.last_action or {}
        if obs.elapsed_s < self.last_elapsed - 1e-6 or (obs.elapsed_s == self.last_elapsed and not la):
            self._reset_state()
        self.last_elapsed = el = obs.elapsed_s

        sig = _sig(obs.image)
        if sig is not None:
            if self.ref is None:
                self.ref, self.still_since = sig, el
            elif _dist(sig, self.ref) > STILL_EPS:
                self.ref, self.still_since, self.tries = sig, el, 0
        still = el - self.still_since if sig is not None else 0.0
        if ESCAPE_MEMORY:
            self._learn_step(sig, el)

        if self.pending is not None:          # the last inner call is still running (watchdog fired)
            if not self.pending.done():
                return self._skip('busy')
            self.pending = None               # it finished late: its reply is dropped

        act = self._replay(sig, el, still, obs)
        if act is not None:
            return act

        began = _time.time()
        fut = self.pool.submit(self.inner.step, obs, tools)
        try:
            act = fut.result(timeout=WATCHDOG_S)
        except _cf.TimeoutError:
            self.pending = fut
            print(f'[robust] watchdog: inner step over {WATCHDOG_S:.0f}s at t={el:.1f}', flush=True)
            return self._skip('watchdog')
        except Exception as e:
            print(f'[robust] inner step raised {e!r} after {_time.time() - began:.1f}s', flush=True)
            return self._skip('error')
        if not self._valid(act, obs):
            return self._skip('invalid')

        if (ESCAPE_MEMORY and sig is not None and still >= ESC_STILL_S and act.tool in ESC_TOOLS
                and self._waiting_source() is not None):
            self.learn = (sig, act.tool, dict(act.params or {}), el)
        return act
