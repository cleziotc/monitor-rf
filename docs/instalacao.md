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

Abra **Configurações** no painel HTTPS. Confira a identidade do equipamento e o certificado antes de cadastrar o bot. A saída HDMI é exclusiva para monitoramento.

1. Informe o nome e a frequência de cada rádio em MHz, entre 76 e 108, com até duas casas decimais. Comece com ganho fixo de 14,4 dB, correção de 0 ppm e janela de RDS de 1 s.
2. Use **Salvar receptores**. Alterar frequência, ganho efetivo ou correção em ppm reinicia a aquisição somente naquele canal e limpa os alarmes e temporizadores dele. Verifique os níveis com a antena instalada antes de calibrar os limites na página Monitor.
3. A associação física continua em `/var/lib/monitor-rf/local.json`, campo `device`. Confira os índices 0 e 1 após reconectar receptores com o mesmo número de série. Alterações manuais do seletor exigem reiniciar o serviço. As escolhas da página ficam em `local.receivers.json`, separado dos limites do monitor.

### Telegram

1. Crie um bot exclusivo com @BotFather, sem webhook ou outro leitor de mensagens. Envie `/start` no privado do bot.
2. Em **Configurações → Alertas pelo Telegram**, ative o bot. Informe o token e o ID numérico do proprietário. Se já estiver cadastrado, deixe o token vazio para mantê-lo.
3. Para usar um grupo, adicione o bot com permissão para enviar mensagens e fotos e informe o ID negativo do grupo. Essa ação habilita a coluna **Grupo**.
4. Marque os destinos de **Alertas e normalizações**. Para receber uma cópia no privado e outra no grupo, ative as duas colunas. Para escolher os destinos do **Relatório diário**, ative o agendamento e selecione a segunda linha de forma independente.
5. Clique em **Salvar Telegram**. O equipamento verifica os novos destinos. Depois clique em **Enviar teste**. Confira o resultado no painel e confirme a chegada de uma mensagem em cada conversa. O teste considera a união dos destinos ativos, mesmo quando o horário do relatório já passou. Os comandos `/status`, `/ultimo` e `/falhas` continuam exclusivos do proprietário no privado.

A v0.4.9 mantém a seleção das versões anteriores. Se havia um grupo configurado, ele continua como único destino até você marcar **Privado** e salvar. O horário permanece o mesmo. Não há cópia retroativa. Ao voltar para a v0.4.8, o bot volta a usar um único destino, priorizando o grupo cadastrado.

A v0.4.2 gera cartões PNG no equipamento com a biblioteca Cairo da instalação HDMI. O envio é feito diretamente ao Telegram. Em um grupo, permita ao bot enviar fotos. Se a imagem falhar, o bot tenta enviar a legenda em texto. Para validar os gráficos, envie `/status` e `/falhas` no privado. O botão **Enviar teste** verifica apenas o texto em cada destino ativo. O teclado de consultas aparece no privado depois da primeira resposta. Grupos podem receber os avisos sem acesso aos comandos. Veja as [regras de duração e agrupamento](historico.md#duração-e-relatório-de-24-horas).

O serviço grava `/var/lib/monitor-rf/telegram.json` com modo 0600. Proteja as cópias de segurança desse arquivo. O painel não devolve o token salvo. Deixar o campo vazio conserva o token. Desativar suspende também a consulta de comandos. Cada destino tem uma fila SQLite de até 500 mensagens e um processo de envio independente. Uma falha no grupo não retém entregas privadas. Desmarcar um destino com o bot ativo cancela as pendências daquele tipo para ele. Uma mensagem já em transmissão ainda pode chegar. Se desligar o bot, os alertas pendentes podem ser reenviados ao reativar o mesmo destino. Em instalações anteriores, as variáveis de ambiente do bot continuam como opção inicial até o primeiro salvamento pela página.

#### Relatório diário

1. No navegador, abra **Configurações → Alertas pelo Telegram**. Com o bot ativo, ligue **Relatório diário · últimas 24 h**. Marque **Privado**, **Grupo** ou ambos na linha **Relatório diário**.
2. Escolha hora e minuto no campo **Horário de Brasília**. O padrão sugerido é 08:00. O fuso é `America/Sao_Paulo`, independentemente do celular usado.
3. Clique em **Salvar Telegram**. Para manter o token já cadastrado, deixe o campo em branco. Para um destino já validado, é possível alterar o horário mesmo sem internet.

O relatório vai aos destinos selecionados na sua linha e usa as 24 horas anteriores à geração. Traz os totais de todas as falhas, até cinco ocorrências recentes e o cartão gráfico de `/falhas`. Sem ocorrências, confirma a ausência de falhas registradas. A consulta manual continua disponível ao proprietário no privado e não interfere na agenda.

Cada destino recebe no máximo um agendamento por data. Se o horário já passou ao ativar, o primeiro agendamento fica para amanhã. Mudar o horário depois de gerar o relatório de hoje não gera outro para o mesmo destino. Se o sistema estava desligado no horário previsto, tenta gerar o relatório ao voltar naquele dia, sem recriar dias passados. Se faltar internet, a fila local aguarda o retorno da conexão. O registro da data ocorre na mesma transação que inclui o relatório na fila. Isso evita novo agendamento após reiniciar, mas uma entrega sem confirmação do Telegram ainda pode ser repetida.

Para interromper os envios automáticos, desligue **Relatório diário** e salve. Isso cancela relatórios pendentes, preservando os alertas normais. Desativar o bot também desliga o agendamento.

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

## Escuta ao vivo pela rede

No Monitor, abra o painel HTTPS com o usuário e a senha habituais. Use um navegador com Web Audio e leitura contínua de respostas HTTP. Toque no botão ao lado da emissora e comece com o volume baixo. O sinal é o recebido pela antena. O som pode chegar com um pequeno atraso em relação à leitura dos medidores. Em RF fraca a escuta pode conter ruído. Se o receptor estiver sem leitura, o botão fica desabilitado.

Cada aba reproduz uma emissora por vez. O áudio mono é filtrado com deênfase de 75 µs e enviado como PCM de 16 bits a 32 kHz. Reserve cerca de 512 kbit/s por ouvinte, além dos cabeçalhos. Até quatro ouvintes por emissora compartilham a mesma conversão. Os blocos de áudio ficam somente em memória. Filas limitadas encerram conexões lentas para preservar a aquisição. O servidor local do HDMI não oferece essa rota.

Após instalar, ouça cada canal, ajuste os volumes e alterne entre os dois. Confira que os horários das leituras de ambos continuam avançando e que a TV permanece sem som e sem botões. Para medir o atraso na instalação, compare o áudio com um rádio FM ao lado do equipamento.

## Login e sessão

Abra o endereço HTTPS do equipamento. Na primeira atualização para a v0.4.6, recarregue a aba depois da reinicialização do serviço. Digite seu usuário e senha e clique em **Entrar**. O sistema conserva a conta administrativa e as contas de consulta existentes.

- O botão **Sair** fica no cabeçalho das cinco páginas web. Ele encerra a sessão desse navegador, inclusive a escuta em outras abas do mesmo perfil. O acesso em outros dispositivos é independente.
- Após 15 minutos sem interação a sessão expira. Cliques, toques, uso da roda do mouse e teclas renovam o prazo. No último minuto, clique em **Continuar** para permanecer conectado. As consultas automáticas e a reprodução de áudio não prolongam a sessão.
- Salve alterações antes de sair ou de se afastar. A expiração descarta edições pendentes. O monitoramento, a gravação do histórico, o HDMI e o Telegram seguem funcionando.
- O serviço guarda as sessões em memória e invalida os acessos quando reinicia. No HTTPS, o cookie de sessão usa Secure, HttpOnly e SameSite=Strict. O painel deixou de aceitar autenticação HTTP Basic. Integrações externas que enviavam esse cabeçalho precisam adotar o novo fluxo de sessão.
- Após seis tentativas incorretas de login a partir do mesmo endereço, aguarde até 30 segundos. Use um perfil de navegador separado em estações compartilhadas e não salve a senha administrativa nelas.

## Usuários de consulta

1. Entre no painel HTTPS com o usuário administrador `fm` e a senha que já utiliza.
2. Em **Configurações → Usuários de consulta**, digite um nome e a senha escolhida. Clique em **Cadastrar usuário**. O cadastro entra em vigor imediatamente.
3. Clique em **Sair** e entre com a nova conta. Para conferir os dois perfis simultaneamente, abra a segunda conta em uma janela privativa.

Use até 48 caracteres no nome, incluindo letras, números, ponto, hífen ou sublinhado. O nome `fm` é reservado. A senha deve ser preenchida e não há regras de complexidade. Prefira uma frase fácil de lembrar, exclusiva da conta. A opção **Mostrar** revela apenas a senha que está sendo digitada.

| Função | Consulta | Administrador fm |
| --- | --- | --- |
| Monitor, limites visíveis, eventos e escuta ao vivo | Sim | Sim |
| Gráficos, logs, filtros e exportação CSV | Sim | Sim |
| Editar limites e tempos de disparo | Não | Sim |
| Ajustar receptores, Telegram e contas | Não | Sim |
| Consultar, instalar ou reverter atualizações | Não | Sim |

Para substituir uma senha, clique em **Trocar senha**, digite a nova e salve. Para remover uma conta, clique em **Excluir** e confirme. A mudança invalida as credenciais anteriores e encerra o envio de áudio daquela conta. As outras contas continuam funcionando.

A instalação dedicada guarda os registros de consulta em `/var/lib/monitor-rf/local.viewers.json` com permissão 0600. Cada senha usa PBKDF2-HMAC-SHA256 com sal aleatório próprio e 600 mil iterações. O painel mostra apenas os nomes. Após tentativas incorretas repetidas, aguarde 30 segundos antes de tentar novamente. A conta administrativa permanece em `/etc/monitor-rf/monitor.env`. Ao voltar para uma versão anterior à 0.4.5, os acessos de consulta deixam de funcionar até reinstalar uma versão compatível. O arquivo de contas permanece no equipamento.

## Cartão microSD

Entre como administrador e vá ao fim de **Configurações**. A leitura ocorre ao abrir a página e a cada minuto enquanto ela permanece aberta. Os valores usam GB decimais, com 1 GB equivalente a um bilhão de bytes.

O painel identifica o cartão SD que contém os dados do Sentinela e lê sua capacidade física. A barra mostra a proporção ocupada do espaço formatado. O cálculo soma a partição do sistema e a de inicialização quando `/boot` pertence a outra partição do mesmo cartão. A reserva do sistema de arquivos fica fora do espaço disponível. A memória interna do Android fica fora da medição.

Se o serviço não conseguir identificar o cartão ou medir o uso, o painel indica leitura indisponível e tenta novamente em um minuto.
