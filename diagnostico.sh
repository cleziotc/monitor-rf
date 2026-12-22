#!/bin/sh
# Somente leitura. Não instala pacotes, não altera a rede e não grava a eMMC.
export LC_ALL=C
echo '--- Placa e sistema ---'
uname -srmo
if test -r /proc/device-tree/model; then tr -d '\000' < /proc/device-tree/model; echo; fi
free -h
lsblk -o NAME,TYPE,SIZE,TRAN
echo '--- Endereços IPv4 ---'
ip -br -4 address
echo '--- Barramentos USB ---'
lsusb
lsusb -t
echo '--- Módulos de recepção ---'
lsmod | grep -Ei 'dvb|rtl28' || true
for tool in rtl_sdr rtl_test; do command -v "$tool" || echo "Ausente $tool"; done
