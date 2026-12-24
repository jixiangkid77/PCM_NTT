"""E10, first step: the transform as one 256 x 256 layer for the array simulator NeuroSim.

Writes the network table, the matrix scaled to [-1, 1] and 256 binary input vectors:

    python experiments/E10/E10_make_layer.py --root <directory with NeuroSIM/>
    ./NeuroSIM/main ./NeuroSIM/NetWork_NTT256.csv 13 13 ./layer_record_NTT256/weightFC0_.csv ./layer_record_NTT256/inputFC0_.csv

The settings of the simulator are listed in experiments/E10/E10_settings.md.
"""
import argparse
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pcm_ntt.transform import find_nth_root_of_unity  # noqa: E402

N, Q, BITS, SEED = 256, 7681, 13, 20260730


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="build/E10")
    root = Path(ap.parse_args().root)
    rec = root / "layer_record_NTT256"
    rec.mkdir(parents=True, exist_ok=True)
    (root / "NeuroSIM").mkdir(exist_ok=True)
    (root / "NeuroSIM" / "NetWork_NTT256.csv").write_text(f"1,1,{N},1,1,{N},0,1\n")
    w, half = find_nth_root_of_unity(N, Q), Q // 2
    with open(rec / "weightFC0_.csv", "w") as f:
        for i in range(N):
            v = [pow(w, i * j % N, Q) for j in range(N)]
            f.write(",".join(f"{(a if a <= half else a - Q) / half:10.5f}" for a in v) + "\n")
    random.seed(SEED)
    with open(rec / "inputFC0_.csv", "w") as f:
        for _ in range(N):
            x = random.randrange(Q)
            f.write(",".join(str(x >> b & 1) for b in range(BITS)) + "\n")


if __name__ == "__main__":
    main()
