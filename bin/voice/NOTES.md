# In-browser live STT fallback: findings (2026-12-11, branch voice-inbrowser-proto)
- Kroko (shipping fallback, 1.28 s chunks) gives first words ~1.55 s on Legion; sherpa-onnx zipformer 2023-06-26 (320 ms chunks) gives ~1.09 s, same WER (4.5%), final 321 ms vs 268 ms, RTF ~0.33.
- NeMo streaming 80 ms / 480 ms exports were unusable; no multi-threaded sherpa wasm build exists for v1.13.7; no smaller-chunk Kroko export exists.
- Floor for this model class: words emit ~0.5 s after they are spoken, so ~0.7-0.9 s is the in-browser best; 300 ms needs the GPU server (shipped, 51a84c2).
- Not adopted: the zipformer is trained on LibriSpeech only (weaker on dictation than Kroko). A drop-in swap is commit 944157b (models.json `live-zip`, new key so cached /stt files don't serve Kroko).
- 9375916 on that branch is measurement tooling only (latency-win.mjs, per-decode timing, `baton.live` override); not for production.
