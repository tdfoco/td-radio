#!/data/data/com.termux/files/usr/bin/bash
# Script de instalação rápida no Termux (Galaxy A71)
set -e

echo "==> Atualizando pacotes do Termux..."
pkg update -y && pkg upgrade -y
pkg install -y python ffmpeg git termux-api util-linux procps

mkdir -p "$HOME/td-radio"
if [ -d "/sdcard/Download/td-radio" ]; then
  echo "==> Copiando arquivos de /sdcard/Download/td-radio para ~/td-radio..."
  cp -n /sdcard/Download/td-radio/agente.py "$HOME/td-radio/" 2>/dev/null || true
  cp -n /sdcard/Download/td-radio/radio.sh "$HOME/td-radio/" 2>/dev/null || true
  cp -n /sdcard/Download/td-radio/config.env.example "$HOME/td-radio/" 2>/dev/null || true
  cp -n /sdcard/Download/td-radio/.gitignore "$HOME/td-radio/" 2>/dev/null || true
fi

chmod +x "$HOME/td-radio/radio.sh" "$HOME/td-radio/agente.py" 2>/dev/null || true

if [ ! -f "$HOME/td-radio/config.env" ] && [ -f "$HOME/td-radio/config.env.example" ]; then
  cp "$HOME/td-radio/config.env.example" "$HOME/td-radio/config.env"
  chmod 600 "$HOME/td-radio/config.env"
fi

echo "==> Configurando início automático no Termux:Boot..."
mkdir -p "$HOME/.termux/boot"
cat > "$HOME/.termux/boot/radio" <<'FIM'
#!/data/data/com.termux/files/usr/bin/sh
termux-wake-lock
sleep 30
exec ~/td-radio/radio.sh
FIM
chmod +x "$HOME/.termux/boot/radio"

echo ""
echo "Pronto! Agora edite ~/td-radio/config.env com suas chaves:"
echo "  nano ~/td-radio/config.env"
echo "E inicie a rádio com:"
echo "  ~/td-radio/radio.sh"
