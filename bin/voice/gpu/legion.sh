#!/usr/bin/env bash
# baton voice on Legion's GPU: the local speech server the baton page uses first when it runs ON Legion (Windows Chrome,
# the desktop app). stt-ws.py, Parakeet TDT 0.6B v2 on the RTX 3070 in the forge-runner WSL distro, a WebSocket on 127.0.0.1:7471
# (Windows reaches it through WSL2 localhost forwarding: no network hop, the audio never leaves Legion). The page falls back to
# in-browser streaming (bin/voice/stream-worker.js) whenever it doesn't answer. User-level only: a systemd --user unit, a venv.
#   bin/voice/gpu/legion.sh setup       once: a venv in forge-runner (~/baton-stt) with onnx-asr + CUDA 12 wheels, and the model
#   bin/voice/gpu/legion.sh ws-setup    copy the server, websockets, the fixed-window encoder (CUDA graph, fix-encoder.py)
#   bin/voice/gpu/legion.sh ws-install  install / restart the user unit baton-stt.service (and copy the server again)
#   bin/voice/gpu/legion.sh ws-status   is it up (unit, port, GPU memory)
#   bin/voice/gpu/legion.sh ws-bench    decode times by audio length + a real-time replay of jfk.wav (no socket)
#   bin/voice/gpu/legion.sh check|bench the older stdio server (stt-server.py), kept as the baseline it was measured against
# Measured 2026-12-11 (Windows Chrome on Legion, tests/voice/latency.mjs): first words ~200 ms after speech starts, final
# ~60 ms after release when quiet, ~220 ms with the GPU and CPU loaded. Runs at normal priority (BATCH_PRIORITY=normal):
# forge-runner batch jobs run at nice 19. Host: $BATON_STT_HOST (default legion). Never mrdubey.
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
    "${SSH[@]}" "$WSL bash -c \"cat > ~/baton-stt/jfk.wav\"" < "$HERE/../clips/jfk.wav"
    "${SSH[@]}" "$WSL bash -lc \"~/baton-stt/.venv/bin/python ~/baton-stt/stt-server.py --bench ~/baton-stt/jfk.wav --model $MODEL\"" ;;
  ws-setup)    # the localhost WebSocket server: websockets + the fixed-shape encoder (CUDA graph), files copied to ~/baton-stt
    put() { { echo "mkdir -p \$(dirname $2); base64 -d > $2 <<'B64'"; base64 "$1"; echo B64; } | "${SSH[@]}" "$WSL bash -ls"; }
    put "$HERE/stt-ws.py" '~/baton-stt/stt-ws.py'; put "$HERE/stt-server.py" '~/baton-stt/stt-server.py'; put "$HERE/fix-encoder.py" '~/baton-stt/fix-encoder.py'
    put "$HERE/../clips/jfk.wav" '~/baton-stt/jfk.wav'
    "${SSH[@]}" "$WSL bash -ls" <<EOF
set -e
cd ~/baton-stt
uv pip install -q --python .venv/bin/python "websockets>=14"
[ -f models/$MODEL/encoder-fixed-600.onnx ] || .venv/bin/python fix-encoder.py models/$MODEL 600
echo ws-setup ok
EOF
    ;;
  ws-bench)    # decode times by audio length + real-time replay through the server's engine (no socket)
    "${SSH[@]}" "$WSL bash -lc \"cd ~/baton-stt && .venv/bin/python stt-ws.py --bench jfk.wav\"" ;;
  ws-install)  # user systemd unit in forge-runner (systemd is on there); linger so it outlives logins
    "$0" ws-setup
    { echo "mkdir -p ~/.config/systemd/user; cat > ~/.config/systemd/user/baton-stt.service <<'UNIT'"; cat "$HERE/baton-stt.service"; echo UNIT
      echo "systemctl --user daemon-reload && systemctl --user enable baton-stt.service && systemctl --user restart baton-stt.service; loginctl enable-linger dev || true"
      echo "sleep 25; systemctl --user --no-pager status baton-stt.service | head -5"; } | "${SSH[@]}" "$WSL bash -ls" ;;
  ws-status)
    "${SSH[@]}" "$WSL bash -lc \"systemctl --user is-active baton-stt.service; ss -ltn | grep 7471; nvidia-smi --query-gpu=memory.used,memory.total,utilization.gpu --format=csv,noheader\"" ;;
  *) sed -n '2,15p' "$0"; exit 1 ;;
esac
