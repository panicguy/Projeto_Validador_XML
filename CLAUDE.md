# Claude Code | Validador NF-e SEFAZ

@AGENTS.md

## Um único ícone

O usuário quer uma única entrada para abrir o validador. Na raiz mantenha
somente ValidadorNFe.exe. Atualize esse mesmo nome após os testes, preservando
dados e qualquer lote em execução. Se estiver bloqueado, deixe o pacote em build/
até que seja possível substituir com segurança. Guarde backups em build/ com
extensão .bak e pacotes de distribuição em dist/. Não crie executáveis com
sufixos de função ou versão nem duplique atalhos na Área de Trabalho.


O histórico técnico, as decisões do usuário, os testes, o build e as pendências
ficam em **AGENTS.md**. Se a importação automática estiver indisponível, leia esse
arquivo e o README antes de alterar o projeto. Responda em português do Brasil.

Na v1.2.0, o caminho principal é **Iniciar · Chrome habitual**, com Edge como
alternativa automática em um Windows sem Chrome. A pessoa só resolve o CAPTCHA
de cada nota. A última correção lê **Eventos e Serviços** da consulta resumida
e o protocolo de **Autorização de Uso**. A conferência em lote na SEFAZ ainda
está pendente. Para retomar as notas que deram erro, use **Reprocessar erros**.

Verifique a versão local e a release antes de reconstruir o EXE. Proteja os dados
da pasta de trabalho e use notas sintéticas nos testes. Ao concluir mudanças,
atualize o guia compartilhado e mantenha este resumo coerente com ele.

Na v1.2.0: Scripts Python importa .py para relatórios sobre
a lista notas, por lote ou após cada resposta do portal. Leia a seção correspondente
no AGENTS.md. A execução ocorre no validador e preserva a intervenção humana no portal.

Na aba Scripts Python, Programa .py inicia manualmente o arquivo original via
QProcess com o Python embutido ou um ambiente à escolha do usuário. É a opção
para imports, programas longos e arquivos auxiliares. Relatório do painel é o
modo separado para a lista notas. Leia o contrato de ambos em AGENTS.md.

## Alerta de cancelamento pelo emitente

Em consultaResumo.aspx, a SEFAZ pode exibir um alerta JavaScript indicando
“Nota fiscal eletrônica cancelada pelo emitente.” O aviso fica fora do corpo da
página. O navegador habitual procura o OK desse aviso somente na janela do lote.
O modo assistido trata o evento dialog. Antes de registrar CANCELADA, o leitor
confere a chave da resposta. A autorização anterior não prevalece sobre o aviso.
Limpe a mensagem entre chaves. Confira tests/test_cancelamento_portal.py antes de
alterar a leitura. A reprodução usa dados sintéticos, sem tocar no lote do usuário.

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
