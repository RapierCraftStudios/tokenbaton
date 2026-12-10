#!/usr/bin/env bash
# baton voice, the GPU-server option, kept as a benchmark: Parakeet TDT 0.6B v2 on Legion's RTX 3070 (forge-runner).
# Evaluated 2026-12-11 against streaming in the browser and NOT used by baton: Legion's GPU and CPU are shared with
# renders and batch jobs, and through the relayed tailnet hop the measured decode was 185-295 ms per update (first words
# ~1 s after speech, final 1.6 s after the end) under that load; in-browser streaming has no network hop at all.
#   tests/voice/gpu/legion.sh setup    once: a venv in forge-runner (~/baton-stt) with onnx-asr + CUDA 12 libraries, and the model
#   tests/voice/gpu/legion.sh check    is it set up (venv, model, GPU)?
#   tests/voice/gpu/legion.sh bench    per-decode times and a real-time replay of bin/voice/clips/jfk.wav (stt-server.py --bench)
# stt-server.py also speaks a stdin/stdout streaming protocol (--stdio) for a bridge over ssh, if this is picked up again.
# Runs at normal priority (BATCH_PRIORITY=normal): forge-runner batch jobs run at nice 19. Host: $BATON_STT_HOST (default
# legion). Never mrdubey.
set -euo pipefail
HOST="${BATON_STT_HOST:-legion}"
[[ "$HOST" == mrdubey* ]] && { echo "not on mrdubey" >&2; exit 2; }
HERE="$(dirname "$(readlink -f "$0")")"
SSH=(ssh -o LogLevel=ERROR -o ConnectTimeout=10 -o ServerAliveInterval=15 -o ServerAliveCountMax=3 "$HOST")
WSL="wsl.exe -d forge-runner -u dev -- env BATCH_PRIORITY=normal"
MODEL="${BATON_STT_MODEL:-nemo-parakeet-tdt-0.6b-v2}"

case "${1:-}" in
  setup)
    "${SSH[@]}" "$WSL bash -ls" <<EOF
set -e
mkdir -p ~/baton-stt && cd ~/baton-stt
[ -x .venv/bin/python ] || uv venv -q --python 3.12 .venv
# onnxruntime-gpu 1.22 is the CUDA 12 build (1.23+ wants CUDA 13); the CUDA/cuDNN libraries come as wheels
uv pip install -q --python .venv/bin/python "onnx-asr[hub]==0.12.*" "onnxruntime-gpu==1.22.0" numpy soundfile \
  nvidia-cudnn-cu12 nvidia-cublas-cu12 nvidia-cuda-runtime-cu12 nvidia-cufft-cu12 nvidia-curand-cu12 nvidia-cuda-nvrtc-cu12
.venv/bin/python -c "import onnxruntime as o, onnx_asr; o.preload_dlls(); onnx_asr.load_model('$MODEL', 'models/$MODEL'); print('model ok')"
EOF
    ;;
  check)
    # (Windows runs the remote command line: only double quotes quote there, and > && | outside them are its own)
    "${SSH[@]}" "$WSL bash -lc \"test -x ~/baton-stt/.venv/bin/python && test -d ~/baton-stt/models/$MODEL && nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv,noheader && echo ok\"" ;;
  bench)
    "${SSH[@]}" "$WSL bash -c \"cat > ~/baton-stt/stt-server.py\"" < "$HERE/stt-server.py"
    "${SSH[@]}" "$WSL bash -c \"cat > ~/baton-stt/jfk.wav\"" < "$HERE/../../../bin/voice/clips/jfk.wav"
    "${SSH[@]}" "$WSL bash -lc \"~/baton-stt/.venv/bin/python ~/baton-stt/stt-server.py --bench ~/baton-stt/jfk.wav --model $MODEL\"" ;;
  *) sed -n '2,13p' "$0"; exit 1 ;;
esac
