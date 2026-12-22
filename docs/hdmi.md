# Tela HDMI do FM Sentinela

A partir da v0.3.1, a TV mostra um painel exclusivo para leitura. O layout usa uma área de 1920 × 1080 e mantém a proporção em outras resoluções. A tela reserva uma margem externa, mostra o relógio de Joinville e o endereço HTTPS do equipamento. CPU e DDR têm temperatura, pico em 24 horas e limite quando informados pelo sistema. O painel local continua consultando o monitor pela interface interna se a Ethernet perder o endereço.

## Como ler as ocorrências

Cada receptor tem sua própria coluna. O número no cabeçalho conta as falhas ativas. Abaixo dos medidores, as linhas exibem o parâmetro, o estado, o início, o fim e a duração. O início corresponde ao disparo confirmado após a temporização configurada. A duração conta desde esse instante. Antes do disparo, o medidor mostra a contagem.

| Estado | Aparência | Duração da exibição |
| --- | --- | --- |
| Em alerta | Fundo, ícone e borda pulsam em vermelho, com texto contínuo | Até confirmar o retorno |
| Normalizado | Verde fixo, com horário final e duração congelada | De 0 a 119 segundos após o retorno |
| Resolvido | Texto e ícone brancos | De 2 a 17 minutos após o retorno |
| Expirado | A linha desaparece | A partir de 17 minutos após o retorno |

A tela coloca primeiro as falhas em aberto, na ordem receptor, RF, áudio, piloto e RDS. Depois vêm as recuperações mais recentes. Cada parâmetro ocupa no máximo uma linha por rádio. Uma reincidência substitui a linha encerrada. A evolução de áudio baixo para possível silêncio mantém o cronômetro inicial. Um receptor que perde a leitura ou apresenta saturação usa a linha do próprio SDR.

As duas colunas usam a altura exigida pela maior pilha, até cinco linhas de cada lado. Os medidores crescem quando as linhas expiram. Sem ocorrências, a área de eventos desaparece. O navegador mantém o histórico local dos últimos 50 registros da sessão, inclusive após a retirada de uma linha da TV.

## Falhas simultâneas e continuidade

Se áudio, piloto e RDS dispararem na mesma estação, o retorno do áudio encerra somente essa linha. Uma queda de RF suspende a avaliação de áudio, piloto e RDS. A perda de leitura USB também não confirma normalizações. As linhas já abertas permanecem até a volta das leituras válidas e a confirmação de cada recuperação.

O serviço de RF registra as transições em memória e calcula os intervalos com o relógio monotônico. Recarregar a página ou reiniciar somente o visualizador preserva os tempos. O reinício do serviço de RF, inclusive durante uma atualização, reinicia as contagens e o histórico em memória. Uma ressintonia limpa as ocorrências do canal afetado. Uma interrupção da consulta local sinaliza a perda de comunicação e a página tenta se reconectar.

## Conferência após instalar

1. No painel da rede, confira a versão, a Ethernet e os dois canais ativos.
2. No HDMI, verifique a hora, o endereço, os níveis e as temperaturas. Use o modo de imagem sem corte de bordas na TV.
3. Em bancada, com os avisos operacionais coordenados, valide que o retorno de um parâmetro preserva os outros alarmes. Não é preciso provocar uma falha na transmissão. Os testes automatizados usam sinais sintéticos.
4. Se apenas a imagem ficar desatualizada após a troca de versão, reinicie somente o visualizador com `systemctl restart monitor-rf-hdmi.service`. Em caso de regressão, abra Atualizações e use **Voltar à anterior**.

## Testes de desenvolvimento

Na raiz do projeto, execute `python3 -m unittest discover -p 'test_*.py' -v`, `node test_panel.cjs` e `python3 teste_fluxos.py`. Os testes cobrem pilhas independentes, limites temporais, reincidência, perda do SDR, atualização de versão e reconexão. Quando Chrome está disponível como usuário comum, o teste do painel também abre os layouts 1920 × 1080 e 1280 × 720 sem hardware. A imagem física do WebKitGTK requer confirmação no BTV.
