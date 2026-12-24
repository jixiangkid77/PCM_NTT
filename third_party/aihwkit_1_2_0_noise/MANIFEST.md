# aihwkit 1.2.0: the PCM noise-model files

Unmodified copies of `src/aihwkit/inference/noise/hermes.py`, `src/aihwkit/inference/noise/pcm.py` and `src/aihwkit/inference/noise/base.py` from the source distribution `aihwkit-1.2.0.tar.gz` on PyPI (SHA-256 `288b00aed52a99f578a2e7ac46fdbf2a9f07e4780c4307eae5827558f1bf2cba`), with its `LICENSE.txt` (MIT). `hermes.py` and `pcm.py` are read by `experiments/E25/E25_g1_aihwkit.py` (G1 of E25), which runs them on the same normal draws as `src/pcm_ntt/devices.py`. `base.py` holds the base class of both models; G1 replaces it by its constructor alone. Its `apply_noise` draws the programming noise, the drift exponents and the read noise anew at each call, the expected noise at one time of inference rather than one device over time. E25 follows one device over time: the programming error, the drift exponent and one normal number for the read noise of each cell are drawn once and kept, which gives the same distribution at each time.

| file | SHA-256 |
|---|---|
| hermes.py | 9f9da7f4d8da6b1457ae04145ef4f69c3e49488261dc75404609002d1388fd99 |
| pcm.py | 2d5621763b19e62de96f9a3f42f82da2afb083e380685bbbe21bb48e559ea2cc |
| base.py | 97d9786715590b03dbea7141e3c1fd15bc96b0445d6d0a28cec5fb8b01bed03a |
| LICENSE.txt | 9648647d2f1301b3505d6757b16584b47fa1f4088b416054198cec830c7c77e6 |
