# Validador NF-e SEFAZ

Sistema para Windows que consulta em lote a situação de Notas Fiscais Eletrônicas (NF-e)
a partir das chaves de acesso de uma planilha Excel.
Feito em Python com PySide6, Playwright, SQLite e openpyxl.

O lote é consultado por chave de acesso. A coluna **VÁLIDA** indica a autorização
da NF-e conforme a resposta recebida. Para validar um XML, é necessário examinar
também o arquivo, o esquema e a assinatura.

## Funcionalidades

- Importação automática de `Pasta1.xlsx` (aba `Planilha1`, coluna `CHAVE ACESSO`) ou de outra planilha.
- Validação local do dígito verificador e identificação de chaves duplicadas.
- Quatro formas de consulta: navegador habitual, modo manual, janela separada e Web Service `NFeConsultaProtocolo` 4.00.
- Painel com contadores, barra de progresso e tempo estimado.
- Iniciar, pausar, retomar, cancelar, reprocessar erros e reconsultar tudo.
- Histórico de consultas, exportação para Excel com cores.
- Bandeja do sistema, notificações do Windows e execução fora da thread da interface.
- Progresso salvo a cada consulta; continua de onde parou.
- Conexão com a conta NoneCap e consulta de saldo nas configurações.

## Windows portátil · v1.2.0

[Baixar ZIP para Windows x64](https://github.com/panicguy/Projeto_Validador_XML/releases/download/v1.2.0/ValidadorNFe-Portable-Windows-x64.zip) · [Releases e SHA-256](https://github.com/panicguy/Projeto_Validador_XML/releases/latest)

1. Extraia o ZIP em uma pasta com permissão de gravação, por exemplo em Documentos.
2. Abra **ValidadorNFe.exe**. O pacote inclui o Python e as bibliotecas, e funciona sem Excel instalado.
3. Importe sua planilha. O pacote traz **Modelo.xlsx** em branco, com a coluna de chave em formato texto.
4. Clique em **Iniciar**. Para o portal, use Windows 10/11 x64 com internet e Chrome ou Edge.
   O programa prefere o Chrome e seleciona o Edge registrado no Windows se o Chrome estiver ausente.
   Mantenha a aba ativa e resolva o captcha de cada chave.

O programa cria a pasta local `dados` e o arquivo de resultados ao lado do executável.
Para distribuir, envie o ZIP original da release. Para atualizar na mesma máquina,
feche o programa e substitua apenas o executável. Em um computador novo, importe
a planilha e informe de novo as credenciais opcionais. A proteção DPAPI vincula
as credenciais ao usuário do Windows. O certificado A1 só é necessário para o Web Service.

### Gerar o executável a partir do código-fonte

Requisitos de desenvolvimento: Python 3.11 e Microsoft Edge ou Google Chrome.
Para gerar o executável, use:

```powershell
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

Para montar o ZIP portátil depois de compilar, execute `.\.venv\Scripts\python tools\portable.py`.
O empacotador testa uma cópia extraída em pasta temporária e gera o ZIP e os hashes em `dist/`.

Na primeira compilação, o build baixa o Python incorporável do python.org, verifica o SHA-256
e extrai a distribuição em build/python-runtime. O ZIP verificado pode ser reutilizado nas próximas compilações.

O script de build cria o ambiente virtual, instala as dependências, roda os testes e gera
`ValidadorNFe.exe` na pasta do projeto. Para rodar sem gerar o executável:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python main.py
```

## Como usar

1. Coloque a planilha `Pasta1.xlsx` na pasta do programa (ou use **Importar planilha**).
2. Formate as chaves como **texto**: uma célula numérica perde dígitos e é marcada como inválida.
3. Clique em **Iniciar**.
4. Em **Chrome habitual** ou **Edge habitual**, deixe a aba da consulta ativa e resolva o captcha de cada nota.
   Se o painel de imagens do hCaptcha continuar aberto por 10 segundos, o validador
   tenta clicar uma vez no texto **Chave de Acesso da NF-e** para fechar as imagens.
   Isso também vale na janela assistida. Mantenha a consulta em primeiro plano e o
   texto visível. Cada nova abertura inicia outra contagem. A chave continua no
   formulário até você concluir o desafio ou terminar o prazo geral da consulta.
   O programa preenche a chave, aguarda a confirmação visível, clica em **Continuar**,
   confere o resultado e abre **Nova Consulta** para a próxima chave.
5. `Resultado_Validacao.xlsx` é atualizado a cada 10 consultas, ao pausar, ao terminar e ao fechar.

### Executar programas Python completos

1. Abra **Scripts Python → Programa .py → Importar .py**. Escolha o arquivo principal
   no diretório do seu projeto. O programa guarda o caminho do arquivo original.
2. Confira a prévia e o interpretador. A versão portátil traz o [CPython
   incorporável 3.14.4 x64](https://www.python.org/downloads/release/python-3144/).
   Para usar dependências externas ou outra versão, selecione **Escolher Python**
   e aponte para o python.exe do ambiente preparado, por exemplo
   `.venv\Scripts\python.exe`. **Usar padrão** volta ao Python incluído.
3. Em **Argumentos**, coloque parâmetros opcionais. Para passar um valor com
   espaços, coloque-o entre aspas duplas. Clique em **Executar Python**.
4. O programa inicia um processo na pasta original do arquivo, sem aplicar o filtro
   de instruções ou o prazo dos relatórios. A prévia mostra até 100 mil caracteres.
   A execução lê o arquivo inteiro do disco, inclusive alterações posteriores.
   O console mostra a saída, os erros e o código de retorno. Responda a input()
   pela caixa inferior. **Interromper** encerra o processo iniciado pelo painel.
5. **Remover da lista** esquece o caminho e preserva o arquivo original. A lista e o
   interpretador ficam em dados/programas.ini. Em outro PC, leve também a pasta do
   projeto com suas dependências e selecione novamente os arquivos.

A execução é manual e tem as permissões do usuário do Windows. Execute somente
código de confiança. Um programa pode modificar arquivos, usar a rede e iniciar
outros aplicativos. O validador não passa uma sessão do navegador, a lista de notas,
cookies ou credenciais como parâmetros. Um programa de uso geral pode abrir sua
própria janela. A resolução do captcha do portal continua com a pessoa.

### Relatórios do painel

A aba **Scripts Python → Relatório do painel** inclui um exemplo pronto. Para criar outro, salve o
texto abaixo como `resumo.py` em UTF-8, escolha **Importar script .py**, confira
a prévia e clique em **Executar no painel**. Use **Salvar saída** para gerar texto.

~~~python
print("Notas analisadas:", len(notas))
for nota in notas:
    print(nota.get("numero"), nota["status"], nota["situacao"])
~~~

- **Executar no painel** recebe uma cópia das linhas atuais, inclusive as repetidas.
  Alterações no script não alteram o banco, o status fiscal ou a planilha original.
- **Executar após cada consulta do portal nesta sessão** processa um resultado
  por vez com `notas` de tamanho 1, após a gravação no modo habitual ou na janela
  separada. Novas tentativas também podem produzir eventos. Confira a saída na aba.
  A opção inicia desligada e se desativa ao trocar de script ou interromper a análise.
- Neste modo, a integração é com a resposta já lida pelo validador.
  O script não recebe uma referência ao navegador, à página, ao captcha, à rede ou às
  credenciais. Importações de módulos, Selenium, Playwright e acesso a arquivos
  pelo script são recusados. Mantenha o desafio sob controle da pessoa.
- Use apenas arquivos confiáveis. O executor aceita um subconjunto de Python para
  relatórios, com condições, laços `for`, listas, dicionários, compreensões,
  f-strings, `len`, `sum`, `min`, `max`, `sorted`, `round`, `print` e outras operações
  listadas em `validador/scripts.py`. Limites de 64 KiB de código, 64 mil caracteres
  por saída e 15 segundos por execução. A validação restringe funcionalidades e não
  oferece garantia de isolamento para código malicioso.
- A importação salva uma cópia em `dados/scripts`. Após editar o original, importe
  de novo para substituir a cópia. Remover apaga somente a cópia do aplicativo.
- Os nomes dos campos ficam em `validador/planilha.py` (segundo item de cada coluna).
  Exemplos disponíveis: `chave`, `status`, `situacao`, `motivo`, `numero`, `valor` e
  `protocolo`. Se não houver valor monetário, use `nota.get("valor") or 0`.

### Consultar créditos no NoneCap

1. Crie uma chave no [painel do NoneCap](https://dashboard.nonecap.com/overview).
2. Abra **Configurações → NoneCap**, cole apenas a chave e clique em
   **Conectar / consultar saldo**. O painel mostra o saldo em créditos.
3. Após a confirmação, o Windows cifra a chave digitada com DPAPI. A variável
   de ambiente opcional NONECAP_API_KEY também é aceita, sem salvar seu valor no disco.
   Ordem de preferência: texto digitado, variável de ambiente, credencial local do NoneCap.

O validador consulta somente a [conta autenticada](https://nonecap.com/api-reference/)
pelo GET /v1/me. A credencial anterior não é enviada ao NoneCap. A consulta de saldo
é opcional e independente do lote. A pessoa continua resolvendo o captcha no portal.

### Demonstração local do hektCaptcha

Em **Configurações**, a opção **Extensão hektCaptcha → Executar demonstração local**
localiza a extensão instalada no Google Chrome e verifica o manifesto, o service worker
e o popup em uma sessão temporária do Chromium do Playwright. Em seguida, abre uma
página de demonstração servida localmente com a [chave pública de testes do hCaptcha](https://docs.hcaptcha.com/#integration-testing-test-keys).
Essa chave de teste fornece uma confirmação sem desafio de imagens. O perfil é excluído
ao terminar e a demonstração é independente das consultas de notas fiscais.

Para disponibilizar o Chromium no ambiente de desenvolvimento, execute
`.\.venv\Scripts\python -m playwright install chromium --no-shell`.
Cada usuário deve instalar a extensão em seu próprio Chrome.

## Metodologia

### 1. Leitura da planilha

A planilha é aberta somente para leitura. Espaços, pontos, traços, barras e o prefixo `NFe`
são removidos das chaves. Cada arquivo importado vira um lote, identificado pelo hash SHA-256,
de modo que reabrir o mesmo arquivo não duplica nada.

### 2. Validação local da chave

A chave tem 44 posições:

| Posições | Conteúdo |
|---|---|
| 1–2 | código da UF |
| 3–6 | ano e mês de emissão (AAMM) |
| 7–20 | CNPJ do emitente (aceita o CNPJ alfanumérico) |
| 21–22 | modelo (55 NF-e, 65 NFC-e) |
| 23–25 | série |
| 26–34 | número da nota |
| 35 | forma de emissão |
| 36–43 | código numérico |
| 44 | dígito verificador |

O dígito verificador usa módulo 11: pesos de 2 a 9, repetidos da direita para a esquerda sobre
as 43 primeiras posições; resto 0 ou 1 resulta em dígito 0, senão `11 - resto`. Letras valem o
código ASCII menos 48. São conferidos também a UF, o mês e o modelo. Chave reprovada recebe
`CHAVE INVÁLIDA` e não é enviada à SEFAZ. Número e CNPJ são extraídos da própria chave.

### 3. Consulta pelo portal

**Navegador habitual (padrão)**

O validador abre uma janela normal do Chrome ou, na ausência dele, do Edge. Usa a acessibilidade
do Windows (UI Automation) na nova janela, somente no domínio da NF-e. Não exige
extensão ou depuração remota. A pessoa resolve o captcha de cada nota. O envio depende
de o navegador informar que a caixa está marcada. O programa verifica os 44 dígitos antes
do envio e exige a chave correspondente para reconhecer a situação da nota.
Se a janela for fechada ou o prazo acabar, a consulta fica pendente para retomada.

**Copiar e colar manualmente (requer Chrome)**

O Windows abre o portal no Chrome com o perfil que o próprio navegador selecionar.
O programa copia cada chave para a área de transferência, uma por vez, e só lê a
resposta ao clicar em **Colar resultado** ou pressionar **Ctrl+V** no painel. A chave e a situação precisam aparecer
no texto. Se houver falha no captcha ou a resposta for de outra nota, a fila aguarda.
Use **Abrir portal no Chrome** para reabrir o formulário se fechar a aba.

**Janela separada (assistido)**

- Abre o Google Chrome instalado em uma janela com perfil próprio. Se o Chrome falhar ao abrir, tenta o Edge.
- Preenche a chave. A pessoa resolve o captcha. O programa clica em **Continuar** uma vez,
  lê o resultado e abre o formulário para a próxima chave.
- O resultado só é aceito se a própria chave consultada aparecer na página.
- Extrai situação, evento de cancelamento, protocolo, data de emissão e valor total.
- Página não reconhecida vira `ERRO NA CONSULTA` e é salva em `dados\diagnosticos`.
  Nenhum status é presumido.
- Uma consulta por vez. A espera pelo captcha tem limite (10 minutos por padrão).

**Como ler o resultado no painel e no Excel**

A consulta por chave verifica a situação da NF-e no portal. A validade de um arquivo
XML exige uma verificação do próprio arquivo. O portal pode mostrar a autorização
na tabela **Eventos e Serviços**. O leitor confere a chave e o protocolo de 15 dígitos
do evento **Autorização de Uso**. Um cancelamento homologado posterior prevalece.

Se a SEFAZ mostrar o aviso **“Nota fiscal eletrônica cancelada pelo emitente.”**,
o modo habitual e a janela separada reconhecem a mensagem, confirmam o OK e
conferem a chave após fechar o aviso. O relatório mostra **CANCELADA** tanto em
Status como em Situação SEFAZ. O motivo preserva o aviso. Uma resposta com
chave diferente não recebe esse resultado.

No Chrome habitual, o validador procura o aviso de cancelamento pelo emitente
mesmo quando ele oculta a página. Se a espera passar de 15 segundos, o painel
pede que você confira a janela da consulta.

O Chrome pode deixar o alerta fora do texto da consulta. O leitor também
confere a faixa **Nota fiscal eletrônica cancelada** e o evento **Cancelamento
pelo emitente** com protocolo. A chave da resposta precisa conferir. Nesse caso,
o cancelamento prevalece sobre a autorização anterior. Uma falha de leitura
continua sem confirmação fiscal. Se o lote parou com a chave pendente, use
**Iniciar** para retomar sem repetir as consultas já resolvidas.

| Resposta ou verificação | Status | Situação SEFAZ |
|---|---|---|
| Autorização de uso confirmada no resumo | VÁLIDA | AUTORIZADA |
| Cancelamento confirmado no portal | CANCELADA | CANCELADA |
| Portal indica que a NF-e não consta na base | NÃO LOCALIZADA | NÃO LOCALIZADA |
| Formato ou dígito inválido na importação | CHAVE INVÁLIDA | NÃO CONSULTADA |
| Chave recusada pelo portal como inválida | CHAVE INVÁLIDA | CHAVE INVÁLIDA |
| Falha de leitura da página | ERRO NA CONSULTA | NÃO CONFIRMADA |

**Reprocessar erros** repete apenas as consultas que falharam. A coluna **Motivo**
detalha o resultado. A consulta com certificado apresenta o código e a mensagem
da SEFAZ quando disponíveis.

### 4. Web Service NFeConsultaProtocolo 4.00

Para consultar sem o navegador, escolha **Configurações → Web Service → certificado A1**.
Selecione o arquivo .pfx ou .p12 com chave privada, digite a senha e clique em
**Salvar configurações**. Volte ao painel e confira se o botão mostra **Iniciar · Web Service**.
O modo selecionado vale para o próximo início da fila. O A1 é usado diretamente na
conexão com o autorizador. Esse modo consulta a situação pela chave, sem hCaptcha.

Em outro computador, configure o A1 novamente no usuário do Windows que usará
o programa. Comece com uma chave de NF-e modelo 55 e confira o retorno antes de
iniciar o lote maior. A configuração inicial usa uma consulta por vez, com
intervalo de 3 s. A fila para ao receber o código 656, de consumo indevido.

- Envelope SOAP 1.2 (`consSitNFe`) enviado ao autorizador da UF da chave
  (endereços de produção da relação oficial do Portal da NF-e; SVAN para MA e SVRS para as demais).
- Autenticação com certificado digital A1 (`.pfx`/`.p12`); validade conferida antes do uso.
- Não devolve data de emissão nem valor total. Não atende NFC-e.
- Ainda não testado com um certificado real.

| Código (cStat) | Status |
|---|---|
| 100, 150 | VÁLIDA |
| 101, 151, 155, 218, evento de cancelamento | CANCELADA |
| 110, 205, 301, 302, 303 | DENEGADA |
| 217 | NÃO LOCALIZADA |
| 236 | CHAVE INVÁLIDA |
| 102, 561, 562, 613 | INVÁLIDA |
| 280–286 (certificado), 656 (consumo indevido) | ERRO, e o lote é interrompido |
| demais | ERRO NA CONSULTA |

### 5. Fila, novas tentativas e limites

- A fila roda em threads separadas da interface; o processo usa prioridade abaixo do normal.
- Intervalo mínimo de 2 s entre consultas (3 s por padrão).
- Web Service: de 1 a 3 consultas simultâneas. Portal: sempre 1.
- Falhas temporárias são repetidas (3 tentativas por padrão), com espera crescente.
- Chaves repetidas são consultadas uma única vez; notas já concluídas não são refeitas.
- Uma falha numa reconsulta não apaga um resultado já obtido.

### 6. Armazenamento e segurança

- SQLite (`dados\validador.db`) com notas, lotes, itens e histórico.
- Cada resultado é gravado assim que chega.
- A senha do certificado e a chave NoneCap são cifradas com a DPAPI do Windows.
- A chave privada só é gravada em disco cifrada, em arquivo temporário apagado em seguida.
- Textos vindos de fora são gravados no Excel como texto, nunca como fórmula.
- O `.gitignore` impede publicar planilhas, certificados, banco e perfil do navegador.

### 7. Planilha de resultados

Colunas: CHAVE ACESSO, STATUS, SITUAÇÃO SEFAZ, MOTIVO, NÚMERO DA NF-E, PROTOCOLO DE
AUTORIZAÇÃO, DATA DE EMISSÃO, CNPJ EMITENTE, VALOR TOTAL, DATA E HORA DA CONSULTA, TENTATIVAS.

| Cor | Status |
|---|---|
| Verde | VÁLIDA |
| Vermelho | INVÁLIDA, CANCELADA, DENEGADA, CHAVE INVÁLIDA |
| Amarelo | PENDENTE, NÃO LOCALIZADA |
| Cinza | ERRO NA CONSULTA |

## Decisões de projeto

- **Consulta de saldo do NoneCap:** a autenticação da conta está disponível nas configurações.
  As consultas ao Portal Nacional permanecem assistidas, com resolução manual de captcha.
- **Sem modo headless no portal**, pois o captcha precisa ser visto por uma pessoa.
- **Automação sem intervenção** exige um caminho oficial: o Web Service com certificado A1.

## Alternativas ainda não implementadas

- **API Consulta NF-e do Serpro:** serviço oficial e pago, por consulta, contratado com e-CNPJ.
- **Distribuição de DF-e:** para quem é parte na nota, com certificado A1 e limite de consultas.

## Testes realizados na v1.2.0

- 88 testes passaram. A suíte verifica importação, exportação, cálculo do dígito,
  mensagens do portal, eventos, cancelamento, divergência de chave, fila, preferências
  e escolha do navegador com registro simulado.
- A leitura do resumo segue o formato observado em uma consulta real. O teste usa
  uma chave sintética. A conferência do lote de produção após a correção está pendente.
- O autoteste da distribuição verifica a criação do cliente de acessibilidade,
  lê um resumo fictício e abre uma página em branco no navegador instalado.
  A verificação do ZIP ocorre em pasta temporária, sem acesso ao lote real.

## Estrutura

| Arquivo | Função |
|---|---|
| `main.py` | ponto de entrada |
| `validador/chaves.py` | validação da chave |
| `validador/status.py` | status, cores e resultado |
| `validador/planilha.py` | leitura e geração do Excel |
| `validador/banco.py` | SQLite |
| `validador/motor.py` | fila, pausa, tentativas e ritmo |
| `validador/portal.py` | consulta assistida (Playwright) |
| `validador/sefaz_ws.py` | Web Service 4.00 |
| `validador/config.py` | preferências e DPAPI |
| `validador/nonecap.py` | autenticação e saldo NoneCap |
| `validador/ui.py` | interface PySide6 |
| `validador/autoteste.py` | verificação do executável |
| `tests/` | testes automatizados |
| `build.ps1` | testes e geração do executável |
