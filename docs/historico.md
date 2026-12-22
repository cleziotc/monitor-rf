# Dados analíticos e logs

O equipamento coleta mesmo sem uma página aberta. Em **Dados analíticos**, escolha uma emissora e uma janela de tempo. O nome, a frequência e o número do canal identificam a série. Se mudar o nome ou a sintonia, a série antiga continua disponível até os registros expirarem.

A cada bloco de 250 ms, o serviço registra os níveis usados pelo painel. O gravador reúne mínimos, máximos, soma e quantidade por minuto. A média exibida é aritmética na unidade indicada, ponderada pela quantidade de blocos válidos. RDS é uma estimativa da energia na faixa de 57 kHz. Também aparecem o valor por bloco, o piso estimado e a proporção de amostras saturadas. Sob RF baixa, a coleta dos parâmetros derivados é suspensa. Na saturação do conversor só o diagnóstico de saturação entra no histórico.

| Janela | Intervalo por ponto e por linha do CSV |
| --- | --- |
| 1 h, 6 h e 24 h | 1 minuto |
| 7 dias | 10 minutos |
| 30 dias | 30 minutos |
| 90 dias | 90 minutos |

Os gráficos preservam os extremos de cada intervalo. Toque ou mova o ponteiro para ler os valores. As lacunas indicam intervalos inteiros sem amostras válidas. Um ponto pode representar um intervalo parcial. O arquivo CSV usa ponto e vírgula e horário de Joinville. Os gráficos térmicos mostram a máxima e a faixa de variação. O CSV informa o horário do pico. As barras mantêm o pico móvel de 24 horas. A TV continua mostrando os sensores disponíveis.

**Logs** permite combinar emissora, período, parâmetro e classificação. Alertas indicam quedas confirmadas pelos temporizadores. Falhas do receptor incluem perda de leitura e saturação. Normalizações registram o retorno. Uma evolução de áudio baixo para possível silêncio deixa outro registro. A lista mostra 50 ocorrências por página, com ordenação por horário. Os eventos transitórios do Monitor e da TV compartilham o mesmo relógio e a mesma prioridade.

## Armazenamento no cartão

- Em modo dedicado, o serviço grava níveis e eventos em `/var/lib/monitor-rf/local.history.sqlite`. Na simulação usa um arquivo separado, `local.demo.sqlite`. Não são gravados áudio nem amostras I/Q.
- O gravador assíncrono solicita gravações a cada 30 segundos, na mudança de minuto e ao receber um evento. O último lote ainda em memória pode se perder em uma interrupção abrupta. Erros de gravação e perdas por fila cheia são sinalizados nas páginas de histórico.
- `thermal.sqlite` mantém os dados anteriores disponíveis e passa a reter até 90 dias. Uma volta à versão anterior pode apagar temperaturas com mais de 24 horas. O arquivo de níveis e eventos permanece no cartão.
- A limpeza segue o relógio do BTV, em ciclos de minuto. Verifique a sincronização de horário. A retenção é móvel, sem recuperação retroativa de eventos da versão anterior. A ocupação varia com as ocorrências. O SQLite reutiliza páginas liberadas.
- As consultas exigem a autenticação da rede no equipamento instalado. A interface local do HDMI não oferece os endpoints de histórico.
