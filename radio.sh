#!/data/data/com.termux/files/usr/bin/bash
# Mantém o agente vivo. Se ele cair, espera 10 s e abre de novo.
cd "$HOME/td-radio" || exit 1
exec 9>.trava
flock -n 9 || { echo "A rádio já está rodando."; exit 0; }
termux-wake-lock
while true; do
  python agente.py
  pkill -f no_duration_filesize   # encerra live órfã, se houver
  sleep 10
done
