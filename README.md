# GitShorts (Python + Kivy)

Feed vertical de repositorios do GitHub, estilo Shorts: deslize para cima/baixo,
toque duas vezes para salvar, README, busca por topico, token opcional,
imagem do repositorio e carregamento sem fim (100 por vez).

Os repositorios aparecem em ordem aleatoria (faixa de estrelas, ordenacao e pagina
sorteadas a cada busca) e nao ha lista fixa: tudo vem direto do GitHub. Sem token o
GitHub limita as buscas (cerca de 10 por minuto); se o limite for atingido o app
mostra um aviso e um botao 'Tentar de novo'.

## Testar no PC
    pip install kivy certifi
    python main.py

## Gerar o APK (Linux, WSL ou Google Colab)
    sudo apt update && sudo apt install -y git zip unzip openjdk-17-jdk python3-pip \
        autoconf libtool pkg-config zlib1g-dev libncurses5-dev libffi-dev libssl-dev cmake
    pip install --user buildozer cython
    buildozer android debug          # primeira vez demora (baixa SDK/NDK)

O APK sai em `bin/`. Copie para o celular e instale (permita "fontes desconhecidas"),
ou use `buildozer android debug deploy run` com o celular em modo depuracao USB.

## Notas
- Sem token a API do GitHub permite 60 req/hora (busca: 10/min). Com token, bem mais.
- O token fica salvo so no aparelho (JsonStore em user_data_dir).
- Para publicar na Play Store: `buildozer android release` e assine o AAB.