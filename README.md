# Monitor RF • FM Sentinela

**Monitor autônomo de recepção FM**
Versão **0.4.10** · BTV B13 · Linux ARM64 · dois receptores dedicados · Ethernet · HDMI

O objetivo é responder a duas perguntas de operação. O sinal de cada emissora chega ao ponto de escuta? Há áudio mesmo quando a portadora continua presente? O equipamento acompanha simultaneamente as duas frequências pelo ar, registra alterações de estado e envia alertas e recuperações pelo Telegram. O painel também funciona sem internet.

| Canal | Emissora inicial | Frequência inicial | Receptor |
| --- | --- | ---: | --- |
| 01 | Classic Pan | 88,3 MHz | USB `1-2` |
| 02 | Jovem Pan | 91,1 MHz | USB `1-1.4` |

Cada receptor permanece sintonizado em sua emissora. O projeto dispensa servidor externo, Proxmox, Zabbix e Wi-Fi. Uma falha de recepção neste ponto, isoladamente, não comprova que o transmissor saiu do ar.

## Portas USB no BTV B13

Na instalação dedicada (`--live --ethernet`), os seletores originais 0 e 1 passam a representar as portas da tabela. A associação é por canal, mesmo que o nome ou a frequência seja alterado. Para inverter as portas ou usar outra topologia, defina por exemplo `FM_USB_PORTS=1-1.4,1-2` em `/etc/monitor-rf/monitor.env` e reinicie o serviço. A primeira porta é a do canal 01. O mapa explícito prevalece sobre os seletores. Sem essa variável, seletores personalizados por série e a execução avulsa continuam com a seleção anterior.

Confira os dois caminhos no Linux com `lsusb -t` e os nomes em `/sys/bus/usb/devices/`. Para este B13, a porta 2 do barramento 1 é `1-2` e a porta 4 do hub na porta 1 é `1-1.4`. Um hub externo muda esses caminhos. Não use o número temporário de dispositivo (Dev). O perfil foi desenvolvido para dongles Realtek 0bda:2838 ou 0bda:2832, com libusb e acesso do serviço aos descritores dos próprios processos em /proc. Evite misturar outros modelos de SDR na mesma máquina.

Em **Configurações** confira o caminho de cada receptor. O serviço só libera dados após confirmar a porta aberta e registra a associação em `journalctl -u monitor-rf.service`. Se faltar uma porta, o canal aguarda e tenta de novo a cada três segundos. Faça o primeiro teste com ambos conectados, depois teste cada um sozinho. Reconecte na mesma porta e confirme a recuperação do canal correto. O vínculo não elimina uma desconexão elétrica.

## Atualização pelo painel

A partir da **v0.3.0-alpha.3**, abra **Atualizações → Verificar versões** no navegador. Confira o número e as notas da release, clique em **Instalar versão** e confirme. Há uma pausa breve na aquisição. Após a reconexão, verifique a versão e os dois canais ativos. Os dados locais permanecem no BTV. Use **Voltar à anterior** se necessário.

O [GitHub Releases](https://github.com/cleziotc/monitor-rf/releases) distribui as versões estáveis. As modificações do aplicativo entram no BTV quando o operador instala a nova versão. A atualização pelo painel dispensa baixar ZIP, copiar arquivos ou usar SSH.

## Experiência de operação

O cabeçalho exibe **Ethernet OK - RF OK** quando o painel de rede está disponível e os dois canais têm leituras de RF normais. O indicador diferencia a espera pela primeira leitura, o sinal abaixo do limite, o alarme de RF e a falha de recepção. Áudio, piloto e RDS continuam com indicadores independentes por canal.

- **HDMI** — o Linux dedicado inicia direto no painel, em tela cheia e apenas para leitura. O cabeçalho informa a URL com o IPv4 obtido pela Ethernet. Se faltar cabo ou DHCP, a tela informa que aguarda um endereço. A aquisição e o painel local usam processos independentes do acesso pela LAN.
- **[Login e sessão](docs/instalacao.md#login-e-sessão)** — entre com a conta habitual e use **Sair** ao terminar. Após 15 minutos sem interação, o navegador volta ao login. As leituras automáticas e a escuta passiva não prorrogam a sessão.
- **Painel na rede** — abra o endereço HTTPS exibido na TV pelo celular ou computador. Cada medidor possui um controle deslizante de nível mínimo e um tempo de disparo de 1 a 300 segundos. Os ajustes são independentes por emissora e sobrevivem a reinicializações.
- **Escuta ao vivo** — no navegador, toque em ▶ ao lado do nome da emissora para ouvir o sinal recebido pela antena. Ajuste o volume de cada canal na aba. Toque em ■ para parar ou em ▶ na outra emissora para trocar. A escuta usa a captura existente, sem alterar ganho, sintonia, medições ou limites. O HDMI continua sem reprodução e sem controles.
- **[Dados analíticos](docs/historico.md)** — gráficos de áudio, RF, piloto e RDS, diagnósticos por emissora e temperatura do sistema. Consulte até 90 dias e exporte o período em CSV. A TV mantém temperatura e pico de 24 horas.
- **[Logs](docs/historico.md)** — alertas, falhas e normalizações por emissora, com filtros, classificação e até 90 dias de histórico persistente.
- **[Auditoria](docs/historico.md#auditoria)** — o administrador acompanha acessos, duração das sessões e alterações de configuração em **Logs → Auditoria**.
- **Configurações** — ajuste nome, frequência, ganho manual ou AGC do sintonizador, correção em ppm e janela de RDS por canal. Confira RF, saturação, piso de ruído e RDS por bloco em tempo real. Mudar a sintonia reabre somente o receptor alterado.
- **[Cartão microSD](docs/instalacao.md#cartão-microsd)** — no fim de Configurações, veja a capacidade total, o espaço formatado, a ocupação e o espaço disponível.
- **[Usuários de consulta](docs/instalacao.md#usuários-de-consulta)** — em Configurações, o administrador `fm` cadastra contas, troca senhas e exclui acessos. Os usuários acompanham as duas emissoras, ouvem o áudio, filtram gráficos e logs e baixam CSV. Os limites aparecem apenas para leitura. Configurações e Atualizações são exclusivas do administrador.
- **Telegram** — em **Configurações**, escolha **Privado**, **Grupo** ou ambos, separadamente para alertas e normalizações e para o relatório diário. Salve e use **Enviar teste** para conferir cada destino. Um bot exclusivo responde ao proprietário no privado. Use `/status` ou `/ultimo` para consultar as últimas leituras dos dois canais. Use `/falhas` para ver o [relatório das últimas 24 horas](docs/historico.md#duração-e-relatório-de-24-horas) com as durações. Em Configurações, escolha o horário de Brasília para o [relatório diário opcional](docs/instalacao.md#relatório-diário). Alertas e normalizações trazem gráficos dos últimos 60 segundos disponíveis e ficam em fila local quando falta internet.
- **Atualizações** — consulte as versões instalada, anterior e estável, as notas da versão e o histórico local. Instalação e reversão exigem confirmação. O monitor confere o SHA-256 do pacote e verifica o serviço após a troca.

## Alertas no monitor web e no HDMI

Cada emissora tem uma pilha independente de até cinco ocorrências. As falhas ativas ficam no topo, com sinalização vermelha piscante e duração individual. Uma recuperação deixa a linha verde por 2 minutos e branca por mais 15 minutos. Depois ela desaparece das duas telas. A página Logs mantém os registros por até 90 dias.

Consulte o [guia da tela HDMI](docs/hdmi.md) para entender a prioridade das falhas, a suspensão de leituras e o comportamento após reinícios.

## O que cada alarme significa

| Medidor | Ponto de partida | Persistência | Objetivo |
| --- | ---: | ---: | --- |
| Áudio L+R | −35 dBr | 10 s | Detectar nível baixo ou possível silêncio |
| RF | −36 dBFS | 3 s | Detectar perda de sinal no receptor |
| Piloto de 19 kHz | −30 dBr | 5 s | Detectar queda do piloto estéreo |
| Faixa de RDS em 57 kHz | −44 dBr | 10 s | Detectar queda da energia na faixa da subportadora |

Os limites iniciais exigem calibração no local. Dez segundos correspondem a 40 blocos consecutivos de 250 ms. Se o áudio voltar antes do disparo, a contagem recomeça. Para encerrar um alarme, o nível precisa superar o limite em pelo menos 1 dB durante 2 segundos. RF baixa suspende os alarmes derivados daquele canal. Uma falha de aquisição USB gera um aviso sobre o receptor.

Com os dois receptores da bancada, comece com ganho fixo de 14,4 dB e AGC desligado. Para investigar oscilações de RDS, compare o valor por bloco com a média de potência de 1 s e o piso estimado. Uma queda pontual no estimador pode ocorrer mesmo com o piloto estável. Veja o [procedimento de bancada](docs/bancada.md#diagnóstico-de-rds).

As leituras são relativas. O medidor de RDS não decodifica PI, PS nem RadioText. A presença de energia nessa faixa não comprova que os dados sejam válidos. O projeto não substitui instrumentação calibrada para medir intensidade de campo ou desvio de pico.

## Como experimentar

Baixe o projeto e abra [painel.html](painel.html) no navegador, fora do visualizador de código do GitHub. Selecione **Silêncio** na Classic Pan, aguarde dez segundos e volte para **Sinal normal**. A demonstração usa dados fictícios, sem acesso ao receptor ou ao Telegram.

Para executar a bancada em Linux com Python 3.11 ou superior, use a raiz do projeto.

~~~bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -p 'test_*.py' -v
python monitor.py
~~~

O servidor de simulação atende em http://127.0.0.1:8080. Para testes com os dois receptores, consulte [Bancada e calibração](docs/bancada.md).

## Instalação dedicada

O repositório contém o software e os serviços para Linux. Não é uma imagem de firmware do B13. Primeiro valide o boot externo, HDMI, Ethernet, refrigeração e as duas USB na revisão da sua placa. Preserve a eMMC durante a bancada.

1. Siga [Instalação no BTV B13](docs/instalacao.md) para configurar Ethernet, HTTPS e o bot.
2. Confira o acesso de manutenção por SSH antes de ativar o HDMI exclusivo. O modo dedicado desativa os logins locais de vídeo.
3. Calibre com as antenas e os ganhos definitivos, valide as notificações e execute o ensaio prolongado.
4. Consulte [Atualizações e reversão](docs/atualizacoes.md) para atualizar pelo painel. O repositório público dispensa token.

## Estado desta versão

**Validação.** A lógica de RF foi exercitada com sinais sintéticos. Os testes locais incluem alarmes, fila de mensagens, HTTP, mudança de endereço, restrições de escrita, verificação do pacote e reversão simulada. No B13, já foram observados boot automático pelo microSD, painel HDMI, painel web e aquisição simultânea. As leituras térmicas foram acompanhadas por cerca de nove horas. Na instalação física, confira a estabilidade das USB, o Telegram real e a recuperação das leituras depois da primeira atualização pelo painel.

| Arquivo | Responsabilidade |
| --- | --- |
| [monitor.py](monitor.py) | Alarmes, painel HTTP, bot e fila SQLite |
| [radio.py](radio.py) | Captura I/Q, demodulação e medidores |
| [appliance.py](appliance.py) | Ethernet, sensores térmicos, histórico e pedidos de atualização |
| [painel.html](painel.html) | Monitor web, dados analíticos, logs, HDMI e demonstração |
| [admin.html](admin.html) | Configurações dos receptores, Telegram e atualizações na LAN |
| [deploy](deploy) | Serviços systemd e tela exclusiva |
| [scripts](scripts) | Instalação, atualização, empacotamento e publicação |
| [Notas da versão](docs/releases/v0.4.10.md) | Alterações e escopo da validação |
