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
- Conexão com a conta CapMonster Cloud e consulta de saldo nas configurações.

## Windows portátil · v1.1.0

[Baixar ZIP para Windows x64](https://github.com/panicguy/Projeto_Validador_XML/releases/download/v1.1.0/ValidadorNFe-Portable-Windows-x64.zip) · [Releases e SHA-256](https://github.com/panicguy/Projeto_Validador_XML/releases/latest)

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
   O programa preenche a chave, aguarda a confirmação visível, clica em **Continuar**,
   confere o resultado e abre **Nova Consulta** para a próxima chave.
5. `Resultado_Validacao.xlsx` é atualizado a cada 10 consultas, ao pausar, ao terminar e ao fechar.

### Conectar a conta CapMonster Cloud

1. Entre no [painel do CapMonster Cloud](https://capmonster.cloud/pt-BR/) e obtenha sua chave de API.
2. Abra **Configurações** no Validador, cole a chave no campo **CapMonster Cloud** e clique em
   **Conectar / consultar saldo**.
3. O programa confirma a autenticação pelo método oficial `getBalance` e mostra o saldo em
   dólares. A chave é salva com a DPAPI do Windows após uma autenticação bem-sucedida.

Também é possível disponibilizar a chave pela variável de ambiente `CAPMONSTER_API_KEY`.
A consulta de saldo é independente da consulta fiscal e continua disponível no modo Web Service.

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
- A senha do certificado e a chave CapMonster são cifradas com a DPAPI do Windows.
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

- **Consulta de saldo do CapMonster:** a autenticação da conta está disponível nas configurações.
  As consultas ao Portal Nacional permanecem assistidas, com resolução manual de captcha.
- **Sem modo headless no portal**, pois o captcha precisa ser visto por uma pessoa.
- **Automação sem intervenção** exige um caminho oficial: o Web Service com certificado A1.

## Alternativas ainda não implementadas

- **API Consulta NF-e do Serpro:** serviço oficial e pago, por consulta, contratado com e-CNPJ.
- **Distribuição de DF-e:** para quem é parte na nota, com certificado A1 e limite de consultas.

## Testes realizados na v1.1.0

- 30 testes passaram. A suíte verifica importação, exportação, cálculo do dígito,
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
| `validador/capmonster.py` | autenticação e saldo CapMonster Cloud |
| `validador/ui.py` | interface PySide6 |
| `validador/autoteste.py` | verificação do executável |
| `tests/` | testes automatizados |
| `build.ps1` | testes e geração do executável |
