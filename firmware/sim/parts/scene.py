"""Deterministic scenario of people walking in front of the sensor, feeding both radars consistently.

Coordinates follow the LD2450 convention: x = left/right (mm, + to the right), y = distance straight
ahead (mm).  Everybody follows a looping list of keyframes (t_s, x_mm, y_mm); between keyframes the
motion is linear, so velocity (and therefore Doppler speed) is exact and repeatable.
"""
import json
import math

from .ld2450 import Target, MAX_TARGETS

GATE_CM = 75
N_GATES = 9
MOVING_CM_S = 8          # radial speed above which a person counts as "moving"
FOV_DEG = 60
LD2450_MAX_Y_MM = 6000
DEFAULT_MOV_SENS = [50, 50, 40, 30, 20, 15, 15, 15, 15]     # LD2410B manual, Table 7
DEFAULT_STAT_SENS = [100, 100, 40, 40, 30, 30, 20, 20, 20]  # gates 0,1 cannot detect static targets


class Person:
    def __init__(self, keys, loop=None):
        self.keys = sorted(keys)
        self.loop = loop or self.keys[-1][0]

    def state(self, t):
        """(x, y, vx, vy) at time t, mm and mm/s."""
        tm = t % self.loop if self.loop > 0 else 0.0
        k = self.keys
        for i in range(len(k) - 1):
            t0, x0, y0 = k[i]
            t1, x1, y1 = k[i + 1]
            if t0 <= tm < t1:
                dt = t1 - t0
                f = (tm - t0) / dt
                return (x0 + (x1 - x0) * f, y0 + (y1 - y0) * f, (x1 - x0) / dt, (y1 - y0) / dt)
        return (k[-1][1], k[-1][2], 0.0, 0.0)


SCENARIOS = {
    "empty": [],
    "still": [Person([(0, 500, 1500), (10, 500, 1500)])],
    "single": [Person([(0, -1500, 3000), (8, 1500, 3000), (16, -1500, 3000)])],
    "pair": [
        Person([(0, -2000, 2000), (10, 2000, 2000), (20, -2000, 2000)]),
        Person([(0, 600, 5000), (10, 600, 1500), (14, 600, 1500), (24, 600, 5000)], 24),
    ],
    "walkers": [
        Person([(0, -2500, 2500), (12, 2500, 2500), (24, -2500, 2500)]),
        Person([(0, 800, 5500), (10, 800, 1300), (14, 800, 1300), (24, 800, 5500)]),
        Person([(0, -1500, 1000), (6, -1500, 1000), (14, 1800, 3500), (18, 1800, 3500), (24, -1500, 1000)]),
    ],
}


def _noise(seed, g):
    return (((seed * 31 + g * 17) * 2654435761) >> 8) % 5


class Scene:
    def __init__(self, people):
        self.people = people

    @classmethod
    def load(cls, name):
        """name = built-in scenario, or path to JSON: [{"loop": 24, "keys": [[t,x,y], ...]}, ...]"""
        if name in SCENARIOS:
            return cls(SCENARIOS[name])
        with open(name) as f:
            spec = json.load(f)
        return cls([Person([tuple(k) for k in p["keys"]], p.get("loop")) for p in spec])

    def _visible(self, t):
        out = []
        for p in self.people:
            x, y, vx, vy = p.state(t)
            if y > 0 and math.degrees(math.atan2(abs(x), y)) <= FOV_DEG:
                r = math.hypot(x, y)
                radial = (x * vx + y * vy) / r / 10.0      # cm/s, + = moving away
                out.append((x, y, r, radial))
        return out

    def ld2450_targets(self, t):
        out = []
        for x, y, r, radial in self._visible(t):
            if y <= LD2450_MAX_Y_MM:
                out.append(Target(round(x), round(y), round(radial)))
        out.sort(key=lambda tg: tg.y_mm)
        return out[:MAX_TARGETS]

    def ld2410_view(self, t, max_mov_gate=8, max_stat_gate=8, mov_sens=None, stat_sens=None, seed=0):
        """What an LD2410B would measure: nearest moving + nearest static target and per-gate energies."""
        mov_sens = mov_sens or DEFAULT_MOV_SENS
        stat_sens = stat_sens or DEFAULT_STAT_SENS
        mov_g = [_noise(seed, g) for g in range(N_GATES)]
        stat_g = [0 if g < 2 else _noise(seed, g + 9) for g in range(N_GATES)]
        mov = stat = None            # (distance_cm, energy)
        for x, y, r, radial in self._visible(t):
            d_cm = r / 10.0
            gate = int(d_cm // GATE_CM)
            if gate >= N_GATES:
                continue
            is_moving = abs(radial) >= MOVING_CM_S
            base = max(0.0, (100 if is_moving else 92) - 0.12 * d_cm)
            arr = mov_g if is_moving else stat_g
            for g in range(max(0, gate - 2), min(N_GATES, gate + 3)):
                if not is_moving and g < 2:
                    continue
                arr[g] = max(arr[g], int(base * (1.0, 0.5, 0.2)[abs(g - gate)]))
            e = int(base)
            if is_moving and gate <= max_mov_gate and e > mov_sens[gate]:
                if mov is None or d_cm < mov[0]:
                    mov = (int(d_cm), e)
            if (not is_moving) and 2 <= gate <= max_stat_gate and e > stat_sens[gate]:
                if stat is None or d_cm < stat[0]:
                    stat = (int(d_cm), e)
        state = (1 if mov else 0) | (2 if stat else 0)
        dists = [v[0] for v in (mov, stat) if v]
        return {
            "state": state,
            "mov_cm": mov[0] if mov else 0, "mov_e": mov[1] if mov else 0,
            "stat_cm": stat[0] if stat else 0, "stat_e": stat[1] if stat else 0,
            "det_cm": min(dists) if dists else 0,
            "mov_gates": mov_g, "stat_gates": stat_g,
        }
