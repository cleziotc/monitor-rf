#!/bin/bash
# Somente para um Linux dedicado com SSH já verificado pelo operador.
set -euo pipefail
[[ $EUID == 0 ]] || { echo 'Use sudo.'; exit 1; }
mask=(getty@tty{1..6}.service autovt@.service)
conf=/etc/systemd/logind.conf.d/90-monitor-rf.conf
state=/etc/monitor-rf/hdmi-masks
case "${1:-}" in
 enable|adopt)
   systemctl is-active --quiet monitor-rf.service
   if systemctl is-active --quiet display-manager.service || systemctl is-enabled --quiet display-manager.service; then
     echo 'Escolha uma instalação minimal sem gerenciador de login gráfico.'; exit 1
   fi
   [[ ! -e "$state" && ! -e "$conf" ]] || { echo 'Já configurado ou configuração existente.'; exit 1; }
   if [[ $1 == adopt ]]; then
     # Migrar a sessão de bancada sem parar o Xorg nem a aquisição.
     testfile=/run/fm-teste.conf
     override=/run/systemd/system/monitor-rf-hdmi.service.d/90-teste.conf
     screen=/usr/local/lib/monitor-rf/screen.sh
     src=$(dirname "$0")/../deploy/screen.sh
     systemctl is-active --quiet monitor-rf-hdmi.service || { echo 'O painel de teste precisa estar ativo.'; exit 1; }
     [[ -f "$testfile" && -f "$override" && -f "$screen" ]] || { echo 'Teste temporário não encontrado.'; exit 1; }
     grep -Fxq "BindReadOnlyPaths=$testfile:/etc/X11/monitor-rf.conf" "$override" || exit 1
     bash -n "$src"
     if ! bash "$src" --config | cmp - "$testfile"; then
       echo 'A configuração detectada difere do teste. Nenhuma alteração aplicada.' >&2
       exit 1
     fi
     cp -an "$screen" "$screen.before-hdmi"
     install -m 644 "$src" "$screen.new"
     mv -f "$screen.new" "$screen"
     rm -- "$override"
     systemctl daemon-reload
     echo 'Configuração HDMI conferida. Inicializador atualizado.'
   fi
   mkdir -p /etc/systemd/logind.conf.d
   printf '[Login]\nNAutoVTs=0\nReserveVT=0\n' >"$conf"
   touch "$state"
   for unit in "${mask[@]}"; do
     if [[ $(systemctl is-enabled "$unit" 2>/dev/null || true) != masked ]]; then
       systemctl mask "$unit"
       echo "$unit" >>"$state"
     fi
   done
   systemctl enable monitor-rf-hdmi.service
   if [[ $1 == adopt ]]; then
     echo 'Painel habilitado para o próximo boot do Linux. Sessão atual preservada.'
     exit 0
   fi
   ;;
 disable)
   test -f "$state"
   systemctl disable --now monitor-rf-hdmi.service
   while read -r unit; do systemctl unmask "$unit"; done <"$state"
   rm -f "$state" "$conf"
   ;;
 *) echo 'Uso: sudo bash scripts/hdmi.sh enable|adopt|disable'; exit 2;;
esac
echo 'Configuração gravada. Reinicie em uma janela de manutenção para aplicar.'
