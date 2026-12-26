"""Plan of E29.1: the sub-transforms that three references reject or repair wrongly in the stages of E29,
by the number and the values of their wrong coefficients, against baselines."""

E29_RUN = "results/E29/20261225_2249"   # the run whose wrong repairs and rejections are sorted
RADIX = 16                              # three references repair wrongly only with radix 16 in that run
SCHEME = "3 references, repair or recompute"
SURROGATES, SURROGATE_SEED = 100, 2911  # baseline `positions`: the values of a sub-transform at random coordinates
CHUNK = 1_000_000                       # surrogates decoded at once

SMOKE = {"INSTANCES": 2, "BATCH": 128}
