# Clear Leaf selected LoRA adapter

This is checkpoint 50 from the balanced refinement-v2 run, not a new training run.
The weights contain 10,911,744 parameters (43,713,480 bytes). SHA-256:
`fd7491b2b26f28bf086e7b9dd96e564e509274e16caf403f5546ddfdd3518488`.

Base: `Qwen/Qwen3-8B`, revision `b968826d9c46dd6066d109eabc6255188de91218`.
Configuration: rank 4, alpha 8, q/k/v/o/gate/up/down projection targets.
The portable config names the upstream base instead of a developer's local folder.
The base is downloaded separately; these adapter weights are not a standalone model.

The Clear Leaf tuning contributions are offered under CC BY-NC 4.0, to the extent
the project owns applicable rights; see ../MODEL_TERMS.md and
../MODEL_NONCOMMERCIAL_LICENSE.txt. LICENSE here preserves the separate upstream
Apache-2.0 terms; it does not grant a new Apache license to Clear Leaf's tuning.
The application code has separate PolyForm Noncommercial terms in the repository root.
Read MODEL_CARD.md for measured limits and export-stage regressions. Applying this
adapter does not establish clinical accuracy or production readiness.
