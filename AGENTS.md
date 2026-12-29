# Validador NF-e SEFAZ | Guia de continuidade

Responda em português do Brasil. O usuário trabalha no Windows, prefere o Chrome
que já utiliza e quer o mínimo de intervenção entre chaves. Leia o pedido mais
recente e confira o estado do disco e do Git antes de editar. Este arquivo é a
referência comum do Codex e do Claude Code. Mantenha também CLAUDE.md atualizado.


## Um único ícone

O usuário quer uma única entrada para abrir o validador. Na raiz mantenha
somente ValidadorNFe.exe. Atualize esse mesmo nome após os testes, preservando
dados e qualquer lote em execução. Se estiver bloqueado, deixe o pacote em build/
até que seja possível substituir com segurança. Guarde backups em build/ com
extensão .bak e pacotes de distribuição em dist/. Não crie executáveis com
sufixos de função ou versão nem duplique atalhos na Área de Trabalho.

## v1.2.0 | Scripts Python

O pedido mais recente exige programas Python completos. A primeira subaba,
Programa .py (validador/programas.py), usa QProcess com início manual. O arquivo
roda em sua pasta original, com argumentos, imports locais, stdin, stdout e stderr,
sem o limite de tempo ou a validação AST dos relatórios. O usuário seleciona o
interpretador ou usa o CPython incorporável de tools/python_portatil.py. Verifique
o hash do ZIP oficial antes de compilar. O autoteste do pacote verifica imports
locais, argumentos e saída com PATH mínimo. Os caminhos ficam em dados/programas.ini.
Preserve o início explícito e a indicação de que o programa tem acesso ao Windows.
Não conecte o executor geral à fila, ao perfil de navegação ou aos segredos da aplicação.

A segunda subaba, Relatório do painel, é independente do executor geral.
A aba `validador/aba_scripts.py` importa e mostra relatórios .py em UTF-8 sem execução
automática no carregamento. Em `ui.py` o evento resultado chama receber apenas nos modos
portal e assistido após a gravação no banco. A opção automática precisa ser marcada a
cada sessão. O script recebe uma lista `notas` apenas com os campos de COLUNAS, sem
acesso a navegador ou credenciais. A fila de relatórios é independente da fila fiscal.
Consulte `validador/scripts.py` para o subconjunto permitido e os limites. Preserve
freeze_support em main.py, o teste do subprocesso no autoteste e os testes Qt com
VALIDADOR_BASE temporário. O pacote publicado v1.1.0 é anterior a essa funcionalidade.

## Alerta de cancelamento pelo emitente

Em consultaResumo.aspx, a SEFAZ pode exibir um alerta JavaScript indicando
“Nota fiscal eletrônica cancelada pelo emitente.” O aviso fica fora do corpo da
página. O navegador habitual procura o OK desse aviso somente na janela do lote.
O modo assistido trata o evento dialog. Antes de registrar CANCELADA, o leitor
confere a chave da resposta. A autorização anterior não prevalece sobre o aviso.
Limpe a mensagem entre chaves. Confira tests/test_cancelamento_portal.py antes de
alterar a leitura. A reprodução usa dados sintéticos, sem tocar no lote do usuário.

## Onde retomar | v1.2.0

- O botão **Iniciar · Chrome habitual** usa o modo `portal`. A pessoa resolve o
  CAPTCHA de cada chave. O aplicativo deve preencher a chave, aguardar a confirmação
  visível, acionar Continuar uma única vez, ler a resposta e passar à próxima nota.
  O usuário relatou que essa sequência avançou em cinco notas no Chrome normal.
- A versão anterior classificou as cinco respostas como erro de leitura. Na página
  que ficou aberta, a chave da quinta nota conferia com a do lote e a tabela
  **Eventos e Serviços** mostrava **Autorização de Uso** com protocolo de 15 dígitos.
  A leitura agora aceita esse layout sem exigir o rótulo Situação Atual.
  O usuário pode clicar em **Reprocessar erros** para repetir apenas as falhas.
  Ainda falta confirmar o lote real depois da correção. Não presuma o resultado
  das outras notas nem altere o histórico para convertê-las em válidas.
- Houve um problema ao abrir outra sessão com perfil vazio e avisos de navegador.
  Preserve a preferência pelo perfil habitual. Em um Windows sem Chrome registrado,
  a versão portátil procura o Edge. O teste de seleção usa registro simulado.
  A consulta real no Edge e o fluxo com certificado A1 ainda requerem validação.
- A planilha armazena chaves. A consulta confirma a situação fiscal da NF-e pela
  chave. Validação de arquivo XML, esquema e assinatura é um escopo diferente.

## Caminhos e contratos

- `main.py` entra em `validador/ui.py` ou executa `--autoteste`. Em `ui.py`,
  a seleção de modo é salva imediatamente. O botão Iniciar mostra o modo ativo.
  Consulte a fábrica de consultores antes de mudar a rota da fila.
- `chrome_habitual.py` usa Windows UI Automation via comtypes em uma thread do motor.
  Limite a interação à janela nova do lote e ao HTTPS do portal oficial da NF-e.
  Mantenha a resolução do desafio com a pessoa. Não interaja com as abas pessoais.
  O aviso de captcha recusado não indica que uma nota seja inválida.
- `portal.py` compartilha interpretação de resultados e mensagens. `manual` exige
  cópia e colagem por escolha explícita. `assistido` usa Playwright em perfil
  separado. `webservice` usa `sefaz_ws.py` com A1 opcional.
- `motor.py` controla fila, pausa, cancelamento, intervalo e tentativas.
  `banco.py` guarda lotes, notas e histórico em SQLite. Uma falha posterior não
  deve apagar um resultado conclusivo. `status.py`, `ui.py` e `planilha.py` precisam
  concordar nos textos de painel, contadores e Excel.
- Exija a própria chave e evidência fiscal para confirmar o resultado. Na tabela
  de eventos, o cancelamento homologado prevalece sobre a autorização. Evite
  confundir estatísticas do cabeçalho com a nota. Ausência explícita, chave inválida
  e erro de leitura têm status distintos. Veja README.md e os testes do resumo.
- `nonecap.py` consulta saldo. `hekt_demo.py` é um diagnóstico isolado de desenvolvimento
  com widget público de teste. Nenhum deles é requisito para as consultas do lote.
- `config.py` usa a pasta do EXE (ou a raiz do código) e DPAPI. Nos testes use
  `VALIDADOR_BASE` apontando para uma pasta temporária. Evite compartilhar o banco
  ou a pasta de trabalho de uma execução real com os testes.

## Verificação e entrega

Windows x64, Python 3.11, PowerShell. Partindo da raiz do repositório:

~~~powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m pytest -q tests
.\build.ps1
.\.venv\Scripts\python tools\portable.py
~~~

- O build gera os tipos COM da UI Automation antes do PyInstaller. Confira o código
  de saída de cada comando. A suíte usa páginas locais, dados sintéticos e um
  navegador instalado. Nenhuma consulta fiscal é necessária para compilar.
- O empacotador verifica o EXE extraído em diretório temporário, com PATH mínimo,
  e gera EXE, ZIP e SHA-256 em `dist/`. O ZIP contém ValidadorNFe.exe, LEIA-ME.txt , Modelo.xlsx e programa_python.py.
  A release inicial desta atualização é
  `v1.1.0`. A cada versão, atualize README e LEIA-ME, confira o hash dos anexos e
  mantenha o histórico de releases. Para atualizar a máquina local, preserve `dados`.
- Antes de publicar, confira a lista de arquivos e o diff. Nunca versionar planilhas
  reais, resultados, chaves reais, certificados, tokens, extensões, perfis, cookies,
  capturas ou diagnósticos. Monte o pacote somente pela lista de arquivos de
  `tools/portable.py`. O modelo é gerado em branco. Publique os binários nas Releases.
- Se uma nova página falhar, reproduza o formato com dados fictícios em
  `tests/test_validador.py`, confira a situação e o protocolo, cancelamento,
  chave divergente e formulário sem resposta. Registre o que foi comprovado
  em teste local e o que ainda depende do portal real.

## Conta NoneCap

A configuração usa validador/nonecap.py para consultar somente os créditos da
conta (GET /v1/me, credits_balance). Use nonecap_api_key protegida por DPAPI
ou NONECAP_API_KEY, sem aproveitar o segredo anterior. Preserve a consulta
manual de saldo separada da fila, do CAPTCHA e dos programas externos. Teste
com respostas sintéticas, sem credenciais reais.


### Alerta e faixa da consulta resumida | segunda correção

O alerta nativo pode ficar fora da árvore do documento. O painel registrou
tempo esgotado, com a chave pendente. A página observada exibia a faixa
NOTA FISCAL ELETRÔNICA CANCELADA e o evento Cancelamento pelo emitente
com protocolo de 15 dígitos, depois da autorização. Leia a faixa ou o evento
com protocolo, exija a chave da nota e dê precedência ao cancelamento.
O Chrome pode dividir a chave formatada em diversos nós. Procure o OK somente
na caixa de cancelamento da janela deste lote. Procure o botão Nova Consulta
somente após salvar a resposta. Um pedido de cancelamento ou uma rejeição não
confirmam o cancelamento. Nunca herde o aviso da chave anterior.
A verificação usa o formato real com dados sintéticos. Ainda falta acompanhar
uma consulta real após o ajuste. Não altere manualmente o histórico do usuário.

### Caixa nativa observada no Chrome

Na consulta real, a janela "www.nfe.fazenda.gov.br diz" ocultou o documento
e a URL. O texto do aviso e o OK ficavam em painéis separados. A confirmação
manual liberou o resumo com situação CANCELADA e evento do emitente.
O Chrome habitual agora procura a caixa antes do documento. Durante o envio,
um segundo leitor COM acompanha a mesma janela caso o clique fique bloqueado.
Confira origem e mensagem antes de acionar OK e valide a chave no retorno.
O painel avisa após 15 segundos de espera. Os testes simulam o bloqueio e a
nota seguinte. Falta confirmar o avanço automático no próximo caso real.

### Painel de imagens do hCaptcha

Nos modos portal e assistido, PrazoImagens conta 10 s desde a primeira leitura
do painel visível, ignorando a caixa de seleção. Cada abertura permite um clique
externo no rótulo da chave, com a janela do lote em foco e a chave conferida.
Preserve a confirmação humana, o prazo geral e o envio único. Ao fechar ou
resolver antes do prazo, descarte a contagem. Veja tests/test_prazo_imagens.py.
Testes com relógio, acessibilidade simulada e página local passaram. Falta
observar o fechamento na versão instalada do Chrome com o portal real.

### Entrega v1.2.0 e consulta A1

O ZIP inclui o Python portátil. A versão inclui os scripts, o tratamento do
cancelamento, a espera do painel de imagens e a consulta manual de saldo NoneCap.
Para A1 use a opção Web Service em Configurações e salve o caminho local e a
senha protegida no Windows do usuário. Produção, modelo 55. Testes usam PFX
sintético, sem certificado do titular. A consulta real com A1 continua pendente.
