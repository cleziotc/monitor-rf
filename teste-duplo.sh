#!/bin/sh
# Executar com o monitor parado, em uma pasta de bancada.
set -eu
command -v rtl_test >/dev/null
command -v timeout >/dev/null
mkdir -p bench-logs
dest=$(mktemp -d bench-logs/duplo.XXXXXX)
echo "Teste simultâneo por 60 s. Arquivos em $dest"
timeout -k 5s 60s rtl_test -d 0 -s 1024000 >"$dest/sdr0.log" 2>&1 &
a=$!
timeout -k 5s 60s rtl_test -d 1 -s 1024000 >"$dest/sdr1.log" 2>&1 &
b=$!
ra=0; rb=0
wait "$a" || ra=$?
wait "$b" || rb=$?
for log in "$dest"/*.log; do echo "$log"; tail -n 15 "$log"; done
echo "Códigos de encerramento $ra / $rb. O esperado ao completar o minuto é 124 em ambos."
echo 'Confira os dois logs inteiros para avaliar amostras perdidas e erros.'
test "$ra" -eq 124 && test "$rb" -eq 124
