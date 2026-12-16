#!/usr/bin/env bash
# baton voice on a Windows PC's own GPU, natively (no WSL): the same local speech server as Legion (legion.sh, which stays
# as it is), for the browser / desktop app on THAT PC. stt-ws.py, Parakeet TDT 0.6B v2 with the fixed-window CUDA-graph
# encoder, a WebSocket on 127.0.0.1:7471 only, the same origin allow-list and Host check: the audio never leaves the PC.
# It runs as a scheduled task of the ssh account, "whether logged on or not" (S4U: no stored password, local only), at
# start-up, at normal priority (a task's default is below normal), restarted if it stops.
#   bin/voice/gpu/gpu-host.sh setup        once: a uv venv (%USERPROFILE%\baton-stt) with onnx-asr + CUDA 12 wheels, the model,
#                                          the server files and the fixed encoder
#   bin/voice/gpu/gpu-host.sh install      setup + (re)register and start the task "baton-stt"
#   bin/voice/gpu/gpu-host.sh status       task state, port, server log tail, GPU memory
#   bin/voice/gpu/gpu-host.sh bench        decode times by audio length + a real-time replay of jfk.wav (no socket)
#   bin/voice/gpu/gpu-host.sh uninstall    stop and remove the task (the venv and model stay)
# Measured 2026-12-16 on the Main PC (RTX 4070 Ti; headless Chrome there, tests/voice/latency.mjs --legion --host main-pc, median
# of 3): first words 1402 -> 328 ms after speech starts, final 104 -> 54 ms after release, WER 4.5% -> 0% (in-browser -> this
# server); decode 15-25 ms; 3.3 GB of GPU memory, no CPU while idle.
# On demand (owner 2026-12-16): the model is dropped after $BATON_STT_IDLE s (default 600) with no audio, freeing its GPU
# memory, and loaded again by the next connection or clip (the page shows "loading voice model…" and the clip waits for it,
# no in-browser fallback). Legion (legion.sh, baton-stt.service) keeps it loaded.
# Host: $BATON_STT_HOST (default main-pc, the owner's Main PC = mrdubey-1). The Main PC takes only this server (owner
# 2026-12-16: the one exception to "no work on mrdubey", see ~/Projects/CLAUDE.md): never lanes, builds or batch jobs.
set -euo pipefail
HOST="${BATON_STT_HOST:-main-pc}"
HERE="$(dirname "$(readlink -f "$0")")"
SSHO=(-o LogLevel=ERROR -o ConnectTimeout=15 -o ServerAliveInterval=15 -o ServerAliveCountMax=3)
MODEL="${BATON_STT_MODEL:-nemo-parakeet-tdt-0.6b-v2}"
IDLE="${BATON_STT_IDLE:-600}"                   # seconds without audio before the model is dropped (0: keep it loaded)
# the baton origins (live 7461/7465, test instances 7462-7469): as in baton-stt.service
ORIGINS="${BATON_STT_ORIGINS:-http://100.105.62.23:746[1-9],https://archlinux.tail4dc289.ts.net:746[1-9]}"

ps() {   # run a PowerShell script (stdin) on the host: copied over as a file (a long stdin into PowerShell stalls)
  local f; f="$(mktemp --suffix=.ps1)"; cat > "$f"
  scp -q "${SSHO[@]}" "$f" "$HOST:baton-stt-step.ps1"; rm -f "$f"
  ssh "${SSHO[@]}" "$HOST" 'powershell -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\baton-stt-step.ps1"; $c = $LASTEXITCODE; Remove-Item "$env:USERPROFILE\baton-stt-step.ps1"; exit $c'
}

case "${1:-}" in
  setup)
    ssh "${SSHO[@]}" "$HOST" 'New-Item -ItemType Directory -Force "$env:USERPROFILE\baton-stt" | Out-Null'
    scp -q "${SSHO[@]}" "$HERE/stt-ws.py" "$HERE/stt-server.py" "$HERE/fix-encoder.py" "$HERE/../clips/jfk.wav" "$HOST:baton-stt/"
    ps <<EOF
\$ErrorActionPreference = "Stop"
Set-Location "\$env:USERPROFILE\baton-stt"
if (-not (Test-Path .venv\Scripts\python.exe)) { uv venv -q --python 3.12 .venv; if (\$LASTEXITCODE) { exit 1 } }
# onnxruntime-gpu 1.22 is the CUDA 12 build (1.23+ wants CUDA 13); the CUDA/cuDNN libraries come as wheels (ort.preload_dlls).
# cuDNN pinned to 9.8 on Windows: 9.29 (what Linux/Legion gets) picks ~100 ms kernels for the encoder's depthwise convs here,
# 1.4-1.8 s per encode instead of ~50 (measured 2026-12-16 on the Main PC's RTX 4070 Ti, driver 617.14)
uv pip install -q --python .venv\Scripts\python.exe "onnx-asr[hub]==0.12.*" "onnxruntime-gpu==1.22.0" numpy soundfile onnx "websockets>=14" \`
  "nvidia-cudnn-cu12==9.8.0.87" nvidia-cublas-cu12 nvidia-cuda-runtime-cu12 nvidia-cufft-cu12 nvidia-curand-cu12 nvidia-cuda-nvrtc-cu12
if (\$LASTEXITCODE) { exit 1 }
.venv\Scripts\python.exe -c "import onnxruntime as o, onnx_asr; o.preload_dlls(); onnx_asr.load_model('$MODEL', 'models/$MODEL', providers=['CPUExecutionProvider']); print('model ok')"
if (\$LASTEXITCODE) { exit 1 }
# the environment baton-stt.service sets, plus the CUDA wheels' bin folders on PATH: preload_dlls loads cuDNN itself, but
# cuDNN loads its engine sub-libraries (cudnn_engines_*64_9.dll) by name later, from PATH (else CUDNN_STATUS_SUBLIBRARY_LOADING_FAILED)
\$bins = (Get-ChildItem -Directory "\$PWD\.venv\Lib\site-packages\nvidia\*\bin" | ForEach-Object FullName) -join ";"
@"
@echo off
set "PATH=\$bins;%PATH%"
set OPENBLAS_NUM_THREADS=1
set OMP_NUM_THREADS=1
set MKL_NUM_THREADS=1
set PYTHONUNBUFFERED=1
set PYTHONUTF8=1
set "BATON_STT_MODELS=\$PWD\models"
set "BATON_STT_ORIGINS=$ORIGINS"
"@ | Set-Content -Encoding ASCII env.cmd
if (-not (Test-Path models\\$MODEL\encoder-fixed-600.onnx)) { .venv\Scripts\python.exe fix-encoder.py models\\$MODEL 600; if (\$LASTEXITCODE) { exit 1 } }
"setup ok"
EOF
    ;;
  install)
    "$0" setup
    ps <<EOF
\$ErrorActionPreference = "Stop"
\$d = "\$env:USERPROFILE\baton-stt"
# what the task runs: env.cmd (setup), then the server; its output to server.log
@"
@echo off
call "\$d\env.cmd"
"\$d\.venv\Scripts\python.exe" "\$d\stt-ws.py" --port 7471 --model $MODEL --idle-unload $IDLE > "\$d\server.log" 2>&1
"@ | Set-Content -Encoding ASCII "\$d\run.cmd"
Stop-ScheduledTask -TaskName baton-stt -ErrorAction SilentlyContinue
# (stopping the task ends its cmd.exe, not the server under it: that one is ended here, else it keeps the port)
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { \$_.CommandLine -match 'baton-stt.+stt-ws\.py' } | ForEach-Object { Stop-Process -Id \$_.ProcessId -Force }
Start-Sleep 1
Unregister-ScheduledTask -TaskName baton-stt -Confirm:\$false -ErrorAction SilentlyContinue
\$a = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c \`"\$d\run.cmd\`"" -WorkingDirectory \$d
\$t = New-ScheduledTaskTrigger -AtStartup
\$p = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType S4U -RunLevel Limited
\$s = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) \`
  -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew
\$s.Priority = 4      # normal (a task's default, 7, is below normal: dictation would wait behind everything)
Register-ScheduledTask -TaskName baton-stt -Description "baton local speech-to-text (Parakeet on the GPU, ws://127.0.0.1:7471 only)" \`
  -Action \$a -Trigger \$t -Principal \$p -Settings \$s | Out-Null
Start-ScheduledTask -TaskName baton-stt
for (\$i = 0; \$i -lt 90; \$i++) { Start-Sleep 1; if (Get-NetTCPConnection -LocalPort 7471 -State Listen -ErrorAction SilentlyContinue) { break } }
Get-NetTCPConnection -LocalPort 7471 -State Listen -ErrorAction SilentlyContinue | Select LocalAddress, LocalPort, OwningProcess | Format-Table -HideTableHeaders
Get-Content "\$d\server.log" -Tail 3
EOF
    ;;
  status)
    ps <<'EOF'
(Get-ScheduledTask -TaskName baton-stt -ErrorAction SilentlyContinue).State
Get-NetTCPConnection -LocalPort 7471 -State Listen -ErrorAction SilentlyContinue | Select LocalAddress, LocalPort, OwningProcess | Format-Table -HideTableHeaders
Get-Content "$env:USERPROFILE\baton-stt\server.log" -Tail 3 -ErrorAction SilentlyContinue
nvidia-smi --query-gpu=memory.used,memory.total,utilization.gpu --format=csv,noheader
EOF
    ;;
  bench)
    ssh "${SSHO[@]}" "$HOST" 'Set-Location "$env:USERPROFILE\baton-stt"; cmd /c "call env.cmd && .venv\Scripts\python.exe stt-ws.py --bench jfk.wav"' ;;
  uninstall)
    ssh "${SSHO[@]}" "$HOST" 'Stop-ScheduledTask -TaskName baton-stt -ErrorAction SilentlyContinue; Unregister-ScheduledTask -TaskName baton-stt -Confirm:$false -ErrorAction SilentlyContinue; "removed"' ;;
  *) sed -n '2,18p' "$0"; exit 1 ;;
esac
