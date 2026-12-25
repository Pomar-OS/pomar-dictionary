#!/usr/bin/env bash
# Dicionário (estilo Dicionário do macOS) e o Consultar (⌃⌘D). Idempotente.
# Uso (root): instalar.sh [usuário] | instalar.sh --remover [usuário]
#   /usr/local/bin/macbook-dicionario                lançador leve (só biblioteca padrão)
#   /usr/local/share/pomar/dicionario/{dicionario,fontes}.py
#   /var/cache/pomar/dicionario/indice.sqlite         índice de todas as palavras (feito aqui, ~5 s)
#   ~/.config/autostart/macbook-dicionario-residente.desktop   o residente atende o ⌃⌘D pelo kglobalaccel
# Dados: pacotes do Ubuntu (mythes-pt-br, dict-wn, dict-gcide, dict-freedict-por-eng, dict-freedict-eng-por).
# O daemon dictd (dependência dos dict-*) fica desligado: os arquivos são lidos direto.
. "$(cd "$(dirname "$0")/../.." && pwd)/lib.sh"
E=$ARQ/dicionario
LIB=/usr/local/share/pomar/dicionario
IDX=/var/cache/pomar/dicionario
REMOVER=0
[ "${1:-}" = --remover ] && { REMOVER=1; shift; }
if [ -n "${1:-}" ]; then
  DESKTOP_USER=$1; UHOME=$(getent passwd "$DESKTOP_USER" | cut -d: -f6 || true)
  [ -n "$UHOME" ] || erro "usuário '$DESKTOP_USER' não existe"
fi
P=$(pgrep -u "$DESKTOP_USER" -x plasmashell | head -1 || true)
S=()
if [ -n "$P" ]; then
  amb(){ tr '\0' '\n' < "/proc/$P/environ" | grep -m1 "^$1=" | cut -d= -f2-; }
  S=(env DISPLAY="$(amb DISPLAY)" XAUTHORITY="$(amb XAUTHORITY)" DBUS_SESSION_BUS_ADDRESS="$(amb DBUS_SESSION_BUS_ADDRESS)"
     XDG_RUNTIME_DIR="$(amb XDG_RUNTIME_DIR)" KDE_FULL_SESSION=true KDE_SESSION_VERSION=5 XDG_CURRENT_DESKTOP=KDE)
fi
sess(){ [ -n "$P" ] && como_user "${S[@]}" "$@"; }

if [ $REMOVER = 1 ]; then
  sess systemctl --user stop macbook-dicionario >/dev/null 2>&1 || true
  pkill -u "$DESKTOP_USER" -f "$LIB/dicionario.py" || true
  sess qdbus org.kde.kglobalaccel /kglobalaccel org.kde.KGlobalAccel.unregister macbook-dicionario consultar \
    >/dev/null 2>&1 || true
  rm -rf "$LIB" "$IDX"
  rm -f /usr/local/bin/macbook-dicionario /usr/local/share/applications/macbook-dicionario.desktop \
        "$UHOME/.config/autostart/macbook-dicionario-residente.desktop"
  update-desktop-database -q /usr/local/share/applications || true
  echo "Dicionário removido (os pacotes de dados ficam)."; exit 0
fi

# 1) Dados (pacotes do Ubuntu; ~45 MB no disco) e o Qt
PKGS="mythes-pt-br dict-wn dict-gcide dict-freedict-por-eng dict-freedict-eng-por python3-pyqt5"
dpkg -s $PKGS >/dev/null 2>&1 || apt_i $PKGS || aviso "Dicionário: faltou algum dicionário (segue com os que houver)"
# o dictd vem junto como dependência; aqui ninguém o usa (economiza memória e uma porta aberta)
systemctl disable dictd >/dev/null 2>&1 || true; systemctl stop dictd >/dev/null 2>&1 || true   # serviço SysV: --now não para

# 2) Programa
install -Dm644 "$E/dicionario.py" "$LIB/dicionario.py"
install -Dm644 "$E/fontes.py" "$LIB/fontes.py"
install -Dm755 "$E/macbook-dicionario" /usr/local/bin/macbook-dicionario
python3 -m py_compile "$LIB/dicionario.py" "$LIB/fontes.py" /usr/local/bin/macbook-dicionario
rm -rf /usr/local/bin/__pycache__
install -Dm644 "$E/macbook-dicionario.desktop" /usr/local/share/applications/macbook-dicionario.desktop
update-desktop-database -q /usr/local/share/applications || true

# 3) Índice de todas as palavras (o app refaz no cache do usuário se um dicionário mudar)
python3 "$LIB/dicionario.py" --indexar "$IDX/indice.sqlite" || aviso "Dicionário: índice não criado (o app cria no primeiro uso)"

# 4) Residente a partir do próximo login; com a sessão aberta, já agora (registra o ⌃⌘D no kglobalaccel)
uinst "$E/macbook-dicionario-residente.desktop" "$UHOME/.config/autostart/macbook-dicionario-residente.desktop"
if [ -n "$P" ]; then
  sess systemctl --user stop macbook-dicionario >/dev/null 2>&1 || true
  # o do autostart (código antigo) também sai: o novo só sobe se o socket estiver livre
  for p in $(pgrep -u "$DESKTOP_USER" -f 'dicionario.py --residente' || true); do kill "$p" 2>/dev/null || true; done; sleep 0.5
  sess systemd-run --user --collect --quiet -u macbook-dicionario /usr/local/bin/macbook-dicionario --residente || true
  echo "Aplicado na sessão aberta."
fi
echo "Dicionário instalado."
