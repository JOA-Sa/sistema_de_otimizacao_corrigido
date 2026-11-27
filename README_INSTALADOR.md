# Gerar o instalador do Command Center Boost

O instalador do Command Center Boost contém o aplicativo e as bibliotecas Python necessárias. O computador de destino não precisa ter Python instalado.

## Requisitos para gerar

- Windows 10 ou 11 de 64 bits
- Python 3 instalado para Windows
- Inno Setup 6
- Conexão com a internet na primeira compilação, para baixar as bibliotecas de criação

## Gerar

Execute `Gerar_Instalador.bat`. O processo prepara um ambiente local em `build`, empacota o aplicativo e cria:

`build\installer\CommandCenterBoost-Setup.exe`

Esse arquivo instala o programa, cria um atalho no Menu Iniciar e oferece a criação de um atalho na área de trabalho. O aplicativo solicitará autorização do Windows ao abrir, pois alguns recursos de manutenção precisam de privilégios de administrador.

A interface moderna usa o Microsoft Edge WebView2 Runtime. Ele já acompanha o Windows 11 e muitas instalações do Windows 10. Se estiver ausente, o aplicativo abrirá a página oficial para instalar o Runtime gratuito.
