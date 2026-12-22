# Atualizações pelo GitHub

A página **Atualizações** (`/atualizacoes`) aparece no painel HTTPS do equipamento instalado. O monitor consulta somente a release estável mais recente de [cleziotc/monitor-rf](https://github.com/cleziotc/monitor-rf/releases). Commits em main não são instalados automaticamente. A v0.3.0-alpha.3 já aceita o pacote v0.3.0 pelo painel. O repositório público dispensa credenciais no BTV.

Compare a versão instalada com a anterior e a estável. Confira as notas, a data da consulta, o estado da Ethernet e a quantidade de canais com leitura. O histórico local exibe as últimas 20 operações concluídas, incluindo tentativas com erro. As datas seguem o horário de Brasília. Na v0.4.1, o painel preserva os códigos HTTP para diagnóstico e omite a origem da distribuição, inclusive nas mensagens de operações anteriores.

Para migrar das versões alpha.1 e alpha.2, siga as [instruções da alpha.3](releases/v0.3.0-alpha.3.md). Essa etapa atualiza o auxiliar local para reconhecer a nova página.

## Acesso opcional se o repositório passar a privado

Crie um token de acesso fino do GitHub limitado ao repositório monitor-rf com Contents em leitura. Use um por equipamento ou instalação e defina expiração. Copie somente o token, em uma linha, no arquivo do BTV. Para criá-lo pela primeira vez, use uma sessão SSH privada.

~~~bash
sudo touch /etc/monitor-rf/github.token
sudo chown root:root /etc/monitor-rf/github.token
sudo chmod 600 /etc/monitor-rf/github.token
sudoedit /etc/monitor-rf/github.token
~~~

O serviço de atualização lê esse arquivo sob demanda. O servidor web não recebe o token do GitHub. Um erro 404 pode significar falta de acesso ou ausência de release estável. [Documentação dos artefatos da API](https://docs.github.com/en/rest/releases/assets).

## Operação

1. Clique em **Verificar versões** e confira a versão oferecida. O serviço exige tag vX.Y.Z, notas e dois artefatos publicados.
2. Escolha uma janela de manutenção. **Instalar versão** interrompe brevemente a aquisição. Se a versão disponível mudou após a consulta, o serviço pede nova revisão.
3. O atualizador confere SHA-256 e a lista de arquivos permitidos, prepara outro diretório, troca o link current e reinicia monitor-rf.service. O código da release é executado como monitor-rf.
4. O teste consulta a API de vídeo durante até 35 s e exige a versão esperada, os canais que já estavam funcionando e o retorno do painel de rede quando estava ativo. Em caso de falha, tenta restaurar a versão anterior e repetir o teste. Não comprova a imagem física na TV nem a entrega pelo Telegram.
5. **Voltar à anterior** troca a versão em uso com a anterior, preservando o diretório local de dados. A interrupção zera temporizadores e eventos em memória. Configuração e SQLite permanecem no disco.

O SHA-256 compara o pacote com o arquivo publicado na mesma release. A confiança depende da conta e do repositório do mantenedor. Os serviços do sistema, atualização privilegiada, visualizador nativo e dependências do Linux não são substituídos pelo pacote. Mudanças nesses componentes exigem manutenção separada. Versões antigas permanecem em disco. Monitore o espaço em /opt/monitor-rf/releases. A reversão cobre falhas detectáveis pelo teste de saúde. Uma interrupção abrupta de energia durante a troca pode exigir recuperação via SSH.

Consulte os registros para diagnóstico.

~~~bash
sudo journalctl -u monitor-rf-update.service -n 80
sudo cat /opt/monitor-rf/update.json
sudo readlink -f /opt/monitor-rf/current
sudo readlink -f /opt/monitor-rf/previous
~~~

Se o painel estiver inacessível mas o monitor ainda estiver respondendo localmente, confira a versão anterior e solicite o retorno via SSH com `sudo touch /run/monitor-rf/rollback`. Se o serviço não iniciar, confira os destinos de current e previous antes de restaurar manualmente o link current para uma versão válida em manutenção.

## Publicar uma versão estável

Para disponibilizar uma modificação pelo painel, inclua o código, um novo número X.Y.Z em `VERSION` e as notas em `docs/releases/vX.Y.Z.md` no mesmo envio à `main`. O fluxo **Publicar release estável** testa, empacota e publica a versão quando `VERSION` muda na branch principal. Builds alpha ficam de fora. O fluxo também aceita a tag correspondente e execução manual na main para repetir uma publicação. Não reutilize números de versão nem mova tags existentes.

- `monitor-rf-vX.Y.Z.tar.gz`
- `monitor-rf-vX.Y.Z.tar.gz.sha256`

Confirme os dois anexos no GitHub Releases. O botão de instalação fica disponível se a consulta encontrar uma versão estável mais nova. O operador escolhe a janela de manutenção. Para validar somente o pacote, use `bash scripts/package.sh`. A publicação manual com `scripts/publish.sh` é uma alternativa para mantenedores com GitHub CLI autenticado.
