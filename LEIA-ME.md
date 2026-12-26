# JustiPDF

Leitor de PDF leve, com assinatura digital por token. Nunca altera o arquivo aberto. Python com PySide6 e PDFium, o motor do Chrome.

Para instalar pronto, veja o [README](README.md). Para rodar pelas fontes:

- **Windows:** dois cliques em `JustiPDF.bat`
- **Linux:** `sh justipdf.sh`
- **Mac:** `sh justipdf.sh`, ou dois cliques em `JustiPDF.command` (antes, uma vez: `chmod +x JustiPDF.command`)

Na primeira vez ele instala o que falta. Precisa do Python 3.10 ou mais novo.

## Atalhos

| Tecla | O que faz |
|---|---|
| Ctrl+O, Ctrl+W, Ctrl+Tab | Abrir, fechar e trocar de documento |
| Ctrl+F, Enter ou F3, Shift+F3 | Localizar, próximo e anterior. Ignora acento, maiúscula e quebra de linha |
| Ctrl+roda, Ctrl++, Ctrl+- | Zoom |
| Ctrl+1, Ctrl+2, Ctrl+0 | Tamanho real, ajustar à largura, página inteira |
| Ctrl+G | Ir para a página |
| Ctrl+C, Ctrl+A | Copiar, selecionar tudo. Dois cliques pegam o número do processo inteiro |
| Ctrl+R, Ctrl+P, F4, F11 | Girar a vista, imprimir, painel lateral, tela cheia |
| Botão do meio | Arrastar a página |

No Mac, Ctrl é a tecla Command.

## Tela

- **Início:** o que se usa lendo. **Arquivo:** documento, certificado e programa.
- **Recentes** (Ctrl+Shift+O): últimos PDFs, pastas usadas e a ficha do arquivo, com local, processo, página em que
  parou e prévia. O alfinete fixa no topo. "Limpar lista" não apaga nenhum arquivo.
- A setinha ao lado do tema (Ctrl+F1) recolhe os botões e deixa mais página. Clicar numa guia traz de volta.
- Todo arquivo abre em 110%, na página em que a leitura parou. Para mudar: `ZOOM_INICIAL` em `visor.py`.

## Salvar só uma página

Ctrl+S, ou o botão da folha com a seta, grava a página aberta em outro PDF, com o nome `arquivo_pagina_5.pdf`.
Também dá pelo botão direito sobre a página. A assinatura digital vale para o arquivo inteiro: a página separada
leva o carimbo só como desenho.

## Assinatura digital

1. Conecte o token e clique na caneta da barra, ou Ctrl+Shift+A.
2. Desenhe na página o lugar do carimbo. Um clique simples usa o tamanho padrão. Esc cancela.
3. Escolha o certificado, clique em Assinar e confirme o nome, que já vem como `arquivo_assinado.pdf`.
4. Digite o PIN.

O original fica intacto e assinaturas anteriores continuam valendo. Só aparecem certificados ICP-Brasil no prazo.
Formato PAdES com SHA-256, sem carimbo do tempo: a hora é a do computador. O programa do token precisa estar
instalado.

- **Windows:** o PIN é digitado na janela do próprio token. O JustiPDF não vê essa senha.
- **Linux:** o token não tem janela própria. O JustiPDF pergunta o PIN, entrega ao token e não guarda. Ele procura
  sozinho o SafeSign, SafeNet, ePass, Watchdata e OpenSC. Se o seu estiver em outro lugar, indique a biblioteca:
  `JUSTIPDF_PKCS11=/caminho/da/biblioteca.so sh justipdf.sh`
- **Mac:** usa o mesmo caminho do Linux, mas ainda não foi testado.

`cadeia/` guarda os certificados públicos das autoridades da ICP-Brasil, que vão junto na assinatura feita fora do
Windows. Se a sua autoridade certificadora mudar, acrescente ali o `.pem` dela.

## Arquivos

| Arquivo | O que faz |
|---|---|
| `justipdf.py` | Janela, abas, barra e atalhos |
| `leitor.py` | Leitura do PDF: desenho, texto, links, marcadores e busca. Não depende da tela |
| `visor.py` | Rolagem, zoom e seleção. Desenha só as páginas à vista, em segundo plano |
| `painel.py` | Miniaturas e marcadores |
| `recentes.py` | Tela Recentes |
| `impressao.py` | Impressão |
| `assinatura.py` | Assinatura com pyHanko, e a leitura dos certificados do Windows. Só carrega ao assinar |
| `token_pkcs11.py` | Token no Linux e no Mac |
| `tela_assinar.py` | Janela de assinar e desenho do carimbo |
| `visual.py` | Ícones e cores, as mesmas do JustiEditor |
| `preferencias.py` | Tema, recentes e onde a leitura parou, em `.justipdf/config.json` na pasta do usuário |
| `registro.py` | Mostra o JustiPDF em "Abrir com" do Windows. Para desfazer: `python registro.py remover` |
| `versao.py` | Número da versão e o repositório das atualizações |
| `atualizador.py`, `telas_atualizar.py` | Busca, confere e instala a versão nova do GitHub |
| `autoteste.py` | Confere o programa empacotado: `JustiPDF --autoteste` |
| `ferramentas/`, `instalador/`, `instalar.sh` | Montagem dos pacotes, instalador e cópia para o site |
| `testes/` | `python -m unittest discover testes`. Precisa também do `pypdf`. O do Linux usa o SoftHSM |

Página digitalizada sem texto aparece normalmente, mas não dá para localizar nem copiar nela (falta OCR).
