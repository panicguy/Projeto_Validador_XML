# Validador NF-e SEFAZ

Sistema para Windows que consulta em lote a situação de Notas Fiscais Eletrônicas (NF-e)
a partir das chaves de acesso de uma planilha Excel.
Feito em Python com PySide6, Playwright, SQLite e openpyxl.

> **Estado atual:** testado com dados fictícios e páginas simuladas. Ainda **não foi validado
> com uma consulta real à SEFAZ**. Confira os primeiros resultados contra o portal.

## Funcionalidades

- Importação automática de `Pasta1.xlsx` (aba `Planilha1`, coluna `CHAVE ACESSO`) ou de outra planilha.
- Validação local do dígito verificador e identificação de chaves duplicadas.
- Duas formas de consulta: Portal Nacional assistido e Web Service `NFeConsultaProtocolo` 4.00.
- Painel com contadores, barra de progresso e tempo estimado.
- Iniciar, pausar, retomar, cancelar, reprocessar erros e reconsultar tudo.
- Histórico de consultas, exportação para Excel com cores.
- Bandeja do sistema, notificações do Windows e execução fora da thread da interface.
- Progresso salvo a cada consulta; continua de onde parou.
- Conexão com a conta CapMonster Cloud e consulta de saldo nas configurações.

## Download para Windows

Baixe o [ValidadorNFe.exe nas Releases](https://github.com/panicguy/Projeto_Validador_XML/releases/latest).
Coloque o arquivo em uma pasta com permissão de gravação e execute-o no Windows 10/11.
O executável inclui o Python e as dependências. Para o modo Portal, é necessário ter
Microsoft Edge ou Google Chrome. Importe sua própria planilha pelo aplicativo.

### Gerar o executável a partir do código-fonte

Requisitos de desenvolvimento: Python 3.11 e Microsoft Edge ou Google Chrome.
Para gerar o executável, use:

```powershell
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

O script cria o ambiente virtual, instala as dependências, roda os testes e gera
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
4. No modo Portal, resolva o captcha na janela que abrir; o programa lê o resultado e segue.
5. `Resultado_Validacao.xlsx` é atualizado a cada 10 consultas, ao pausar, ao terminar e ao fechar.

### Conectar a conta CapMonster Cloud

1. Entre no [painel do CapMonster Cloud](https://capmonster.cloud/pt-BR/) e obtenha sua chave de API.
2. Abra **Configurações** no Validador, cole a chave no campo **CapMonster Cloud** e clique em
   **Conectar / consultar saldo**.
3. O programa confirma a autenticação pelo método oficial `getBalance` e mostra o saldo em
   dólares. A chave é salva com a DPAPI do Windows após uma autenticação bem-sucedida.

Também é possível disponibilizar a chave pela variável de ambiente `CAPMONSTER_API_KEY`.
A consulta de saldo é independente da consulta fiscal e continua disponível no modo Web Service.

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

### 3. Consulta assistida pelo portal (Playwright)

- Abre o Edge ou o Chrome em janela visível, com perfil separado do navegador pessoal.
- Preenche a chave; **a pessoa resolve o captcha**; o programa aciona "Continuar".
- O resultado só é aceito se a própria chave consultada aparecer na página.
- Extrai situação, evento de cancelamento, protocolo, data de emissão e valor total.
- Página não reconhecida vira `ERRO NA CONSULTA` e é salva em `dados\diagnosticos`.
  Nenhum status é presumido.
- Uma consulta por vez. A espera pelo captcha tem limite (10 minutos por padrão).

O leitor foi escrito sem acesso à página real de resultado, que só aparece após o captcha.
Se for preciso ajustá-lo, veja a função `interpretar` em `validador/portal.py`.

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

## Testes realizados

- 19 testes automatizados (`pytest`): dígito verificador, importação e exportação, preservação
  da planilha original, códigos do Web Service, certificado PFX, DPAPI, leitura de página,
  pausa, cancelamento, novas tentativas e o fluxo do Playwright numa página local simulada.
- Teste da interface com um consultor falso, numa pasta temporária.
- Executável conferido com `ValidadorNFe.exe --autoteste` (lê a planilha e abre o Edge,
  sem consultar) e por abertura e fechamento da janela.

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
