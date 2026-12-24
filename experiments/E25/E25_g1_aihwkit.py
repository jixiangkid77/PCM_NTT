"""G1 of E25: the device models against the aihwkit source on the same normal draws.

The unmodified aihwkit 1.2.0 noise-model files in third_party and `pcm_ntt.devices` get the
same draws over a grid of targets and read times; programmed conductance, drift exponent and
read conductance are compared value by value. The files import torch for elementwise operations
only; a small numpy stand-in replaces it, and the normal draws (randn_like) are handed over from
the list both sides read. Of aihwkit itself the files need only g_max of the conductance converter
and the constructor of BaseNoiseModel (in base.py, kept beside them), which the stand-in provides.
"""
import sys
import types
from collections import deque
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from pcm_ntt.devices import MODELS  # noqa: E402

THIRD = ROOT / "third_party" / "aihwkit_1_2_0_noise"


class _T(np.ndarray):
    """numpy array with the two torch methods the noise models call."""

    def clamp(self, min=None, max=None):  # noqa: A002
        return np.clip(self, min, max).view(_T)

    def clamp_(self, min=None, max=None):  # noqa: A002
        np.clip(self, min, max, out=self)
        return self


_DRAWS: deque = deque()


def _randn_like(x):
    d = _DRAWS.popleft()
    assert d.shape == np.shape(x), (d.shape, np.shape(x))
    return np.array(d, dtype=float).view(_T)


def _install_stand_ins():
    torch = types.ModuleType("torch")
    torch.Tensor = _T
    torch.abs = lambda x: np.abs(x)
    torch.clamp = lambda x, min=None, max=None: np.clip(x, min, max).view(_T)  # noqa: A002
    torch.log = lambda x: np.log(x)
    torch.zeros_like = lambda x: np.zeros_like(x)
    torch.randn_like = _randn_like
    # imported by pcm.py for its custom-drift class, which this check does not use
    torch.min, torch.max, torch.sort = np.min, np.max, np.sort
    torch.from_numpy = lambda x: np.asarray(x).view(_T)
    torch.equal = lambda a, b: bool(np.array_equal(a, b))
    autograd = types.ModuleType("torch.autograd")
    autograd.no_grad = lambda: (lambda f: f)
    torch.autograd = autograd
    sys.modules["torch"] = torch
    sys.modules["torch.autograd"] = autograd

    class BaseConductanceConverter:  # the models only need g_max from it
        pass

    class SinglePairConductanceConverter(BaseConductanceConverter):
        # defaults of aihwkit 1.2.0 (converter/conductance.py): g_max 25 uS, g_min 0
        def __init__(self, g_max=None, g_min=None):
            self.g_max = 25.0 if g_max is None else g_max
            self.g_min = 0.0 if g_min is None else g_min

    class BaseNoiseModel:
        def __init__(self, g_converter=None):
            self.g_converter = g_converter

    for name, attrs in (
        ("aihwkit", {}), ("aihwkit.inference", {}), ("aihwkit.inference.converter", {}),
        ("aihwkit.inference.converter.base", {"BaseConductanceConverter": BaseConductanceConverter}),
        ("aihwkit.inference.converter.conductance",
         {"SinglePairConductanceConverter": SinglePairConductanceConverter}),
        ("aihwkit.inference.noise", {}),
        ("aihwkit.inference.noise.base", {"BaseNoiseModel": BaseNoiseModel}),
    ):
        mod = types.ModuleType(name)
        mod.__dict__.update(attrs)
        sys.modules[name] = mod


def _load(fname):
    ns = {"__name__": f"aihwkit_third_party_{fname[:-3]}"}
    exec(compile((THIRD / fname).read_text(encoding="utf-8"), str(THIRD / fname), "exec"), ns)
    return ns


def _close(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    return np.abs(a - b) <= np.maximum(1e-12 * np.maximum(np.abs(a), np.abs(b)), 1e-15)


def compare():
    """Values compared and values that differ by more than 1e-12 relative, for each model."""
    _install_stand_ins()
    hermes, pcm = _load("hermes.py")["HermesNoiseModel"], _load("pcm.py")["PCMLikeNoiseModel"]
    ref = {"hermes1": hermes(num_devices=1), "hermes2": hermes(num_devices=2), "pcmlike": pcm()}
    branch = [0.0945, 0.1591, 0.16, 0.3039, 0.3055]        # both sides of every branch point
    g = np.unique(np.concatenate([np.linspace(0.0, 1.0, 201), [1e-9, 1e-7, 1e-4, 0.001, 0.01],
                                  [b * (1 + s) for b in branch for s in (-1e-9, 0.0, 1e-9)]]))
    # the last pass has no programming noise, so that the read noise is evaluated at the targets
    passes = [(t, False) for t in (1.0, 1.0 + 1e-6, 10.0, 1e3, 1e6, 1e7)] + [(1e3, True)]
    G, rng, rows = np.repeat(g, 64), np.random.default_rng(20261222), []
    for name, dev in MODELS.items():
        n = bad = 0
        for t_rel, exact in passes:
            xi, zeta, eta = rng.standard_normal((3, G.size))
            xi = np.zeros_like(xi) if exact else xi
            _DRAWS.clear()
            _DRAWS.extend([xi, zeta, eta])
            uS, t = G * dev.g_max_uS, (t_rel - 1.0) * dev.t0_s
            with np.errstate(divide="ignore", invalid="ignore"):
                gp = np.asarray(ref[name].apply_programming_noise_to_conductance(uS.copy().view(_T)))
                nu = np.asarray(ref[name].generate_drift_coefficients(uS.copy().view(_T)))
                gr = np.asarray(ref[name].apply_drift_noise_to_conductance(gp.copy().view(_T), nu.view(_T), t))
            p, v, s = dev.program(G, xi), dev.drift_nu(G, zeta), (t + dev.t0_s) / dev.t0_s
            r = dev.read(p, dev.drifted(p, v, s), s, eta)
            for a, b in ((gp, p * dev.g_max_uS), (nu, v), (gr, r * dev.g_max_uS)):
                n += a.size
                bad += int((~_close(a, b)).sum())
        rows.append({"model": name, "values": n, "differ": bad})
    return rows
