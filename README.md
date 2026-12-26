# JustiPDF

Leitor de PDF leve para Windows, Linux e Mac, com assinatura digital por token. Nunca altera o arquivo aberto.
Feito pela [RODSOFT](https://rodsoft.com.br/produto/justipdf).

## Instalar

### Windows 10 ou 11

Baixe o [JustiPDF-Windows-Setup.exe](https://github.com/nihause/justipdf/releases/latest/download/JustiPDF-Windows-Setup.exe)
e siga Avançar, Avançar, Concluir. Não pede administrador. Se o Windows avisar que o editor é desconhecido, clique em
**Mais informações** e em **Executar assim mesmo**.

### Linux

Abra o terminal, ou no VS Code o menu **Terminal > Novo terminal**, cole e aperte Enter:

```bash
curl -fsSL https://rodsoft.com.br/instalar/justipdf | sh
```

O instalador descobre o sistema, baixa o pacote certo, confere o arquivo, instala na sua pasta de usuário e cria o
atalho no menu. Serve para Ubuntu 22.04, Debian 12, Fedora 36 ou mais novos, em processador Intel ou AMD de 64 bits.

### Mac

O mesmo comando funciona no Terminal do Mac e já escolhe entre chip Apple e Intel. Se preferir o instalador:

- [Chip Apple (M1 ou mais novo)](https://github.com/nihause/justipdf/releases/latest/download/JustiPDF-Mac-arm64.dmg)
- [Intel](https://github.com/nihause/justipdf/releases/latest/download/JustiPDF-Mac-x86_64.dmg)

Abra o `.dmg` e arraste o JustiPDF para Aplicativos. Na primeira vez o Mac bloqueia, porque o programa ainda não tem
a assinatura da Apple: vá em **Ajustes do Sistema > Privacidade e Segurança** e clique em **Abrir Mesmo Assim**.

## Atualizar

O programa procura versão nova ao abrir e pergunta antes de instalar. Para procurar na hora: guia **Arquivo**, botão
**Atualizar**. Preferências e recentes ficam em `.justipdf`, na pasta do usuário, e não são tocados.

## Desinstalar

- Windows: Configurações > Aplicativos > JustiPDF.
- Linux: `rm -rf ~/.local/share/justipdf ~/.local/bin/justipdf ~/.local/share/applications/justipdf.desktop`
- Mac: arraste o JustiPDF de Aplicativos para o Lixo.

## Rodar pelas fontes

```bash
git clone https://github.com/nihause/justipdf.git
cd justipdf
sh justipdf.sh
```

No Windows, dois cliques em `JustiPDF.bat` (precisa do Python 3.10 ou mais novo). O que cada arquivo faz está em
[LEIA-ME.md](LEIA-ME.md).

## Publicar uma versão

1. Aumente `DIST` (ou `VERSAO`) em `versao.py` e escreva o que mudou em `NOVIDADES.md`.
2. Faça o commit e envie a etiqueta com o mesmo número:

```bash
git commit -am "JustiPDF 1.4 dist 2"
git tag v1.4-d2
git push origin main v1.4-d2
```

O GitHub monta e testa os quatro pacotes e publica a versão. Se algum teste falhar, nada é publicado. Quem já tem o
programa recebe o aviso sozinho.

## Licenças

Os componentes livres usados estão em [LICENCAS.txt](LICENCAS.txt). © RODSOFT.
