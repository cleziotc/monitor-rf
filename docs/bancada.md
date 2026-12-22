# Bancada de RF e execução manual

Bancada para BTV B13 com Ethernet e dois RTL-SDR Blog V3. Cada dongle mantém uma frequência. O serviço processa as duas entradas em paralelo e não alterna a sintonia. Não contém configuração de Wi-Fi. O sistema Linux precisa ter apenas a Ethernet configurada. Não há imagem de boot neste pacote.

| Receptor inicial | Emissora | Frequência |
| --- | --- | --- |
| 0 | Classic Pan | 88,3 MHz |
| 1 | Jovem Pan | 91,1 MHz |

## Demonstração sem equipamento

Na raiz do projeto, abra painel.html diretamente no navegador. Selecione “Silêncio” em uma das emissoras, mantenha a aba aberta por 10 segundos e consulte os eventos. Restaure o sinal normal e observe a recuperação. Experimente um limite ou tempo diferente na outra estação e pressione “Salvar limites”. A demonstração isolada simula leituras e mensagens no próprio navegador. Os dados são fictícios. Se o navegador permitir, os ajustes ficam no armazenamento local. O relógio da simulação depende da execução da aba. Não insira senhas no arquivo.

O painel integrado ao servidor usa as leituras de Python e salva limites no equipamento. O comando /status do bot retorna a última medição dos dois canais. Como são simultâneos, não há espera por uma varredura. O botão /status no painel mostra uma prévia local. A aquisição ao vivo continua mesmo com todas as abas fechadas.

## Antes de instalar

1. Valide Linux ARM64 por mídia externa compatível com a revisão da placa. Preserve a eMMC até conferir o mecanismo de recuperação. A etiqueta B13 indica 5 V / 2 A. Não confirma a corrente disponível em cada USB. O V3 consome tipicamente 270–280 mA por receptor, sem acessórios alimentados pelo coaxial. Verifique estabilidade e aquecimento com ambos ligados. Se houver quedas, teste um hub com fonte própria e sem retorno de alimentação ao BTV.
2. Conecte a rede cabeada e faça uma reserva DHCP no roteador. O programa usa o IPv4 informado e não altera o Linux. Use um cabo ou uma pequena extensão de boa qualidade se os corpos metálicos dos SDRs impedirem a conexão lado a lado. Evite forçar as portas.
3. Se usar uma única antena de recepção, use divisor de RF de duas vias próprio para FM, com impedâncias e conectores adequados. Não use um T simples. Considere perda de divisão, perda de inserção e perdas dos cabos ao calibrar. Mantenha a alimentação pelo coaxial desativada. Não conecte uma saída de transmissor aos receptores.
4. Em Debian ou Armbian com Python 3.11 ou mais recente, instale dependências e confira a bancada. Use um usuário comum com acesso USB e permissão para gravar na pasta da aplicação. Instalar os pacotes requer privilégios administrativos.

~~~sh
sudo apt update
sudo apt install python3 python3-numpy python3-scipy rtl-sdr usbutils iproute2
sh diagnostico.sh
sh teste-duplo.sh
~~~

Confira nos dois logs se ambos abriram a 1,024 MS/s e se houve perdas, falhas ou travamentos. A expiração de timeout com código 124 é esperada ao fim de um minuto. Só execute esse teste com o monitor parado. Se o driver DVB ocupar o SDR, identifique o conflito antes de alterar o sistema.

## Executar

Na pasta do projeto, o modo padrão usa sinais sintéticos. Copia presets.json para local.json na primeira execução e inicia o painel em http://127.0.0.1:8080. O servidor de simulação usa blocos sintéticos repetidos. Para simular falhas por menus, abra o HTML diretamente. Não reaproveite o JSON da versão de varredura.

~~~sh
python3 -m unittest -v
python3 monitor.py
~~~

Para iniciar os dois dongles pelo cabo de rede, use Bash. Informe o IPv4 atribuído à Ethernet do BTV. Use o usuário fm com uma senha exclusiva de pelo menos 12 caracteres. A senha do painel e as credenciais do bot são variáveis de ambiente desta sessão.

~~~bash
read -rp 'IPv4 da Ethernet do BTV ' FM_BIND
read -rsp 'Senha local do painel ' FM_PASSWORD
echo
export FM_PASSWORD
python3 monitor.py --bind "$FM_BIND" --live
~~~

Acesse http://IP-DO-BTV:8080 pelo navegador, substituindo IP-DO-BTV pelo endereço do equipamento. O modo HTTP usa autenticação básica sem criptografia. Restrinja-o à bancada isolada. Na rede de operação use HTTPS com certificado confiável para o nome ou endereço acessado, mantendo os arquivos de chave fora do repositório. Não exponha o painel na internet.

Para o Telegram, use um bot próprio já iniciado com /start no chat privado, sem webhook ou outro leitor de atualizações. Pare a instância anterior com Ctrl+C, mantenha as variáveis do painel e execute com os caminhos do seu certificado. Sem Telegram, retire --telegram. Não compartilhe o token nem grave segredos no Git.

~~~bash
read -rsp 'Token do bot ' FM_TOKEN
echo
read -rp 'ID numérico do usuário autorizado no Telegram ' FM_OWNER
export FM_TOKEN FM_OWNER
python3 monitor.py --live --telegram --bind "$FM_BIND" --cert /etc/fm/cert.pem --key /etc/fm/key.pem
unset FM_PASSWORD FM_TOKEN FM_OWNER
~~~

Configure o relógio do Linux para America/Sao_Paulo e mantenha a hora sincronizada. A consulta ao Telegram pode acrescentar alguns segundos à entrega. Sem internet o monitor mantém o processamento e a fila SQLite com até 500 mensagens por proprietário. A fila descarta as mais antigas ao atingir a capacidade. Pode haver reenvio após queda. Alarmes ativos, contagens e os últimos 50 eventos do painel ficam na RAM. Na execução manual, as variáveis precisam ser provisionadas novamente a cada sessão. Para inicialização automática use o instalador descrito no README.

## Calibração e funcionamento

O JSON local contém o seletor device e o ganho fixo solicitado em dB para cada SDR. Os índices 0 e 1 podem inverter após reconectar. Prefira dois números de série distintos aceitos por rtl_sdr -d, conferindo na saída do processo qual dispositivo foi aberto. Use seletores alfanuméricos inequívocos quando disponíveis. Não escreva EEPROM durante a primeira bancada. Depois de qualquer mudança de ganho, receptor, antena ou divisor, repita a calibração. Verifique a identificação após reiniciar e após retirar cada dongle individualmente.

| Medidor | Limite ilustrativo | Tempo inicial | Interpretação |
| --- | ---: | ---: | --- |
| Áudio L+R | −35 dBr | 10 s | RMS após filtro de 60 Hz a 15 kHz e deênfase de 75 µs |
| RF | −36 dBFS | 3 s | Potência complexa após filtro de canal, com ganho fixo |
| Piloto | −30 dBr | 5 s | Energia integrada em 19 kHz ±25 Hz |
| Faixa de RDS | −44 dBr | 10 s | Energia em 57 kHz ±2,4 kHz com desconto estimado do ruído |

O slider controla o mínimo e o campo aceita de 1 a 300 segundos. O traço branco acompanha o ajuste. Salvar reinicia a contagem dos critérios alterados. Um alarme ativo exige 2 s com nível pelo menos 1 dB acima do limite para encerrar. Evite limites próximos ao máximo da escala. Faça testes comparativos em condições normais e de falha antes de ativar avisos.

- A aplicação abre dois processos rtl_sdr contínuos a 1,024 MS/s, com deslocamento de sintonia de 256 kHz. Descarta o primeiro meio segundo e avalia blocos sucessivos de 250 ms. O áudio RMS exclui os transitórios dos filtros e a FFT usa 200 ms de cada bloco. Um disparo em 10 s exige 40 blocos consecutivos abaixo do limite. Um bloco com leitura normal zera a contagem de disparo. A entrega pelo Telegram tem sua própria latência.
- Possível silêncio em L+R significa áudio abaixo do limite e também em −50 dBr ou menos pelo tempo ajustado. O valor de −50 é uma heurística de bancada. Um alarme de áudio baixo pode evoluir para silêncio. Pausas de programação, cancelamento em mono, multipercurso e ruído podem afetar o diagnóstico.
- Falta de amostras ou possível saturação do conversor geram aviso do receptor e zeram as contagens. O serviço tenta reabrir o SDR após falha de aquisição. RF abaixo do mínimo suspende a análise dos três indicadores derivados. Avisos já abertos são preservados até haver leitura válida de recuperação. A detecção de atraso não garante identificação de toda perda USB.
- dBr aqui significa potência média referida à amplitude de desvio de 75 kHz. É uma escala relativa interna. Os medidores não são instrumentos certificados, não medem potência de transmissão, injeção de pico nem campo em dBµV/m. O piloto não comprova separação estéreo. Energia na faixa RDS não garante dados decodificáveis, PI correto ou identidade da estação.
- Antes de uso permanente, execute 24 horas com os dois receptores e monitore temperatura, CPU, perdas USB, tempo de processamento, retorno após queda de rede, recuperação e alarmes reais do bot. Compare com um receptor de referência. Validar o B13 e decodificar grupos RDS são etapas pendentes.

## Desenvolvimento

O pacote pode ser importado em um repositório Git. Execute os testes Python e a lógica do painel com Node.js antes de publicar. O teste de painel usa um DOM simulado. O teste HTTP executa o servidor em loopback com cliente local e autenticação. Nenhum teste usa o Telegram real. requirements.txt atende ao uso alternativo em um ambiente virtual. Node.js é usado somente para o teste do painel.

- [Ficha do RTL-SDR Blog V3](https://www.rtl-sdr.com/wp-content/uploads/2018/02/RTL-SDR-Blog-V3-Datasheet.pdf)
- [Código do rtl_sdr](https://github.com/osmocom/rtl-sdr/blob/master/src/rtl_sdr.c)
- [Referência RDS da UIT](https://www.itu.int/rec/R-REC-BS.643/en)
- [Telegram Bot API](https://core.telegram.org/bots/api#getupdates)

Para exercitar dois processos locais que imitam a saída de rtl_sdr por cerca de 11 segundos, execute `python3 teste_fluxos.py` no Linux. A simulação isola o executável temporário no próprio processo e não acessa o hardware. Espera-se apenas um aviso de silêncio na Classic Pan.

## Diagnóstico de RDS

1. Confira o comando de cada receptor com `ps -C rtl_sdr -o args=`. O valor de `-f` fica 256 kHz abaixo da estação devido ao deslocamento digital. A opção `-g 14.4` solicita ganho manual de 14,4 dB. Usar `-g 0` seleciona ganho automático do sintonizador. O controle da página se refere a esse estágio. O valor exibido é o solicitado ao programa, sem telemetria do ganho instantâneo. Altere ppm apenas com uma referência de frequência conhecida.
2. Em **Configurações**, compare RF, saturação, RDS por bloco, RDS no monitor e piso estimado. A página lê o bloco mais recente a cada segundo. A captura processa quatro blocos por segundo. A potência estimada inclui a banda de 54,6 a 59,4 kHz com desconto do ruído das faixas vizinhas. Se a diferença for negativa ou muito pequena, o indicador chega ao fundo da escala.
3. O sistema calcula a média das diferenças de potência, incluindo as negativas, antes de converter para dBr. A janela padrão reúne quatro blocos (1 s). Aumentá-la pode retardar o disparo e a recuperação. O tempo do alarme continua exigindo leituras consecutivas do indicador filtrado. A opção de 0,25 s reproduz o cálculo por bloco da alpha.2. Trocar a janela limpa a média e a contagem de RDS sem reabrir o dispositivo.
4. Com ganho fixo, compare os dois indicadores de RDS e confira o piloto. Se a queda persistir, confira a recepção com um decodificador RDS de referência e investigue antena, interferências e saturação antes de reduzir o limite. Uma janela maior não corrige uma falha de recepção.
