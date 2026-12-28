# Validador NF-e SEFAZ | Guia de continuidade

Responda em português do Brasil. O usuário trabalha no Windows, prefere o Chrome
que já utiliza e quer o mínimo de intervenção entre chaves. Leia o pedido mais
recente e confira o estado do disco e do Git antes de editar. Este arquivo é a
referência comum do Codex e do Claude Code. Mantenha também CLAUDE.md atualizado.

## Onde retomar | v1.1.0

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
- `capmonster.py` consulta saldo. `hekt_demo.py` é um diagnóstico isolado de desenvolvimento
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
  e gera EXE, ZIP e SHA-256 em `dist/`. O ZIP contém ValidadorNFe.exe, LEIA-ME.txt e Modelo.xlsx.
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
