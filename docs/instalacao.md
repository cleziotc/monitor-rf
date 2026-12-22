# Instalação no BTV B13

## Pré-requisitos

Use uma distribuição Linux mínima dedicada com systemd, Python 3.11 ou superior, APT, DRM/KMS e Xorg funcionais. O alvo é Debian ou Armbian ARM64 com GTK 3 e WebKitGTK 4.1. Não instale sobre uma máquina de uso geral. A compatibilidade da placa depende da imagem, do kernel e do DTB. [Relato de hardware do EducaBox](https://github.com/educabox/educabox/blob/main/boxes/btv13.md).

Valide HDMI com o monitor conectado, inclusive após partida a frio. Use 1920 × 1080 ou 1280 × 720. Configure somente Ethernet por DHCP, faça reserva de endereço no roteador e confira o fuso America/Sao_Paulo. Verifique o acesso SSH administrativo por outra máquina e tenha uma alternativa de recuperação por mídia externa.

O kit usa um B13 e dois V3, uma antena de recepção por SDR ou um divisor de duas vias apropriado. A fonte indicada na etiqueta é 5 V / 2 A. Verifique estabilidade e possíveis quedas de tensão. Caso falte espaço lateral, use extensões USB curtas. Confira as orientações de [bancada](bancada.md).

## Preparar o sistema

Obtenha o repositório privado de uma estação autorizada, por clone ou ZIP. Não coloque tokens na URL. Para transferência ao B13, copie os arquivos do projeto sem credenciais nem a pasta .git. Entre na raiz dos fontes no B13. Identifique a interface de rede e substitua eth0 se necessário.

~~~bash
ip -br -4 addr
sudo bash scripts/install.sh eth0
sudo systemctl status monitor-rf.service monitor-rf-update.path
sudo journalctl -u monitor-rf.service -n 60
~~~

O instalador cria dois usuários de serviço, um certificado local de 365 dias, uma senha aleatória e os diretórios de aplicação. O modo inicial já tenta abrir os dois SDRs. A instalação não reinicia o BTV. O monitor começa com o Telegram desativado.

| Item | Local |
| --- | --- |
| Código ativo | /opt/monitor-rf/current |
| Ajustes locais e fila | /var/lib/monitor-rf |
| Configuração e segredos | /etc/monitor-rf |
| Componentes fixos | /usr/local/lib/monitor-rf |

O HTTPS usa a porta 8443, usuário `fm` e a senha gerada em `/etc/monitor-rf/monitor.env`. Consulte-a somente em uma sessão privada. Confira a impressão digital do certificado por SSH e configure confiança no certificado local, ou substitua panel.crt e panel.key por um par emitido pela sua autoridade interna. A chave deve ser legível por root e pelo grupo monitor-rf, com modo 0640. Não abra o painel na internet.

~~~bash
sudo grep '^FM_PASSWORD=' /etc/monitor-rf/monitor.env
sudo openssl x509 -in /etc/monitor-rf/panel.crt -noout -fingerprint -sha256
~~~

O endereço acompanha o DHCP a cada 3 segundos. O certificado inicial contém o IPv4 disponível durante a instalação e monitor-rf.local. Se o endereço mudar, renove o certificado com o IP correto ou use um nome configurado no seu DNS com certificado correspondente. O instalador não cria registros DNS nem configura mDNS.

## SDRs e bot

Confira os seletores dos dois receptores e o ganho em `/var/lib/monitor-rf/local.json`. Os índices 0 e 1 são pontos de partida. Confira a associação após reiniciar. Aplique mudanças de dispositivo ou ganho reiniciando o serviço. Limites e temporizações são aplicados na própria página.

Para o Telegram, crie um bot dedicado, inicie uma conversa privada com /start e edite o arquivo de ambiente local. Defina FM_TELEGRAM com o valor `--telegram`, FM_TOKEN com o token e FM_OWNER com o identificador numérico do proprietário. Não inclua o token nas mensagens, no repositório ou no painel HDMI.

~~~bash
sudoedit /etc/monitor-rf/monitor.env
sudo systemctl restart monitor-rf.service
~~~

## HDMI exclusivo

O B13 de bancada expôs a Mali em `card0` e o controlador Meson em `card1`. O Xorg tentou usar a Mali como dispositivo principal e terminou com `no screens found`. O painel abriu no monitor Full HD com o driver `modesetting`, `AutoAddGPU` desativado, `AccelMethod` em `none` e o controlador HDMI selecionado por `kmsdev`.

A cada início, o visualizador aguarda o primeiro conector HDMI-A conectado em `/sys/class/drm` e gera `/run/monitor-rf-x/xorg.conf` com a numeração atual. A aquisição continua independente. Para inspecionar a configuração prevista sem abrir o Xorg, execute `sudo bash /usr/local/lib/monitor-rf/screen.sh --config`. Durante a espera por uma tela, o serviço pode aparecer ativo mesmo sem imagem.

Faça esta etapa por SSH após confirmar que consegue reconectar. Exige Linux sem display manager. O script mascara os logins em tty1 a tty6 e a criação automática de terminais virtuais. Habilita o Xorg no VT1 e o visualizador WebKitGTK com conta separada, sem desktop, menus, barra de endereço ou interação de teclado e mouse. O endpoint de vídeo escuta apenas em 127.0.0.1 na porta 8091, sem comandos de escrita. A rede usa outro endpoint com autenticação. Se o visualizador encerrar, o systemd tenta iniciá-lo novamente.

### Instalação nova

~~~bash
sudo bash scripts/hdmi.sh enable
~~~

### Migrar um teste de bancada em andamento

Use esta alternativa somente se o painel já estiver visível com `/run/fm-teste.conf` e o ajuste temporário `90-teste.conf`. Antes de reiniciar, entre na raiz do código atualizado e mantenha uma segunda conexão SSH confirmada.

~~~bash
sudo bash scripts/hdmi.sh adopt
systemctl is-enabled monitor-rf-hdmi.service
systemctl is-active monitor-rf.service monitor-rf-hdmi.service
~~~

O comando compara a configuração gerada com a do teste. Se forem diferentes, o comando encerra sem gravar alterações. Se forem idênticas, ele salva o inicializador anterior em `/usr/local/lib/monitor-rf/screen.sh.before-hdmi`, instala o novo, retira o ajuste temporário do systemd e habilita o modo exclusivo. A sessão que já está na tela continua rodando com a configuração de teste até ser encerrada. A atualização por release do painel não instala esse componente de sistema.

Confira o resultado com o monitor ligado ao iniciar o Debian pelo microSD. Essa configuração não altera o U-Boot, a seleção de mídia ou a eMMC. Valide separadamente se o aparelho liga pelo cartão sem pressionar UPDATE.

### Verificação e recuperação

Reinicie em uma janela de manutenção. A inicialização normal deve mostrar somente o painel depois que o Linux assumir o vídeo. Firmware, bootloader, mensagens do kernel e ambiente de recuperação ficam fora do controle da aplicação. O modo de apresentação não bloqueia acesso físico à mídia, inicialização externa ou intervenção no bootloader.

Em caso de tela escura ou para voltar à manutenção local, use SSH. O script de reversão desfaz as máscaras que registrou e desativa a tela exclusiva. Reinicie para restaurar as sessões locais.

~~~bash
sudo journalctl -b -u monitor-rf-hdmi.service -n 100
sudo bash scripts/hdmi.sh disable
~~~

## Aceite antes de colocar em operação

- Ligar com e sem cabo. Conferir indicação de IP, obtenção posterior do endereço e reação à troca de DHCP.
- Conferir imagem em tela cheia e ausência de acesso a desktop, menus e terminais pelo teclado. Desligar e religar a TV. Confirmar que o sinal de RF continua sendo processado.
- Validar o ganho e cada indicador contra receptor conhecido. Desconectar um SDR e confirmar que a outra rádio permanece ativa.
- Simular 9 s e 10 s de áudio baixo em bancada, recuperação, falha de internet e entrega posterior pelo Telegram.
- Verificar reinício, sessão de SSH e restauração. Rodar por 72 horas e registrar temperatura, perdas USB e uso de CPU e memória.
