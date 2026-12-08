# Residência PRO — app Android (APK)

O APK abre o **mesmo** Residência PRO que você usa no computador. Os dados continuam no mesmo
Firestore, então:

- o que você registra no celular aparece no computador, e vice-versa;
- o bot do **Telegram** continua funcionando igual (comandos, vinculação e revisões concluídas por lá);
- não existe uma "segunda base": é a mesma conta, o mesmo login.

## O que o app faz além do navegador

- Envia PDFs e imagens (simulados, caderno, cronograma), inclusive vários de uma vez.
- Usa o microfone nos recursos de voz (pede permissão na primeira vez).
- Baixa arquivos (PDFs da Biblioteca, backups) direto na pasta **Downloads**.
- Abre links do Telegram, WhatsApp, e-mail e sites externos no app certo.
- Mantém o login ("Manter-me conectado") mesmo fechando o app.
- Tela cheia no visualizador de imagens das questões.
- Botão **Voltar** do Android funciona; na tela inicial ele oferece Recarregar, Trocar endereço e Sair.
- Tela própria de "Sem conexão", com botão para tentar de novo.

## Como gerar o APK (sem instalar nada no computador)

1. As pastas `android/` e `.github/` já estão no repositório. O Streamlit Cloud as ignora: o site continua igual.
2. No GitHub, abra a aba **Actions** → **Gerar APK do Residência PRO** → **Run workflow**.
3. Preencha:
   - **Endereço do seu app**: o mesmo que você abre no computador (ex.: `https://residencia-pro.streamlit.app`).
     Pode deixar vazio: o app pergunta o endereço na primeira vez que abrir;
   - **Número da versão**: `1` na primeira vez.
4. Aguarde uns 5 minutos até ficar verde. Abra a execução e, em **Artifacts**, baixe
   **ResidenciaPRO-APK** (vem em .zip; dentro está o `.apk`).

## Como instalar no celular

1. Envie o `.apk` para o celular (Google Drive, WhatsApp para você mesmo, cabo USB…).
2. Toque no arquivo. O Android vai pedir para **permitir instalar apps desta origem**: permita.
3. Se o Play Protect avisar "app não reconhecido", toque em **Mais detalhes → Instalar mesmo assim**
   (acontece com todo app que não vem da Play Store).
4. Abra o Residência PRO, entre com seu usuário e marque "Manter-me conectado".

## Atualizar depois

Rode a automação de novo com um **número de versão maior** (2, 3, …) e instale por cima.
O login e as configurações são mantidos, porque o APK é sempre assinado com a mesma chave.

## Chave de assinatura (segredos do GitHub)

O repositório é público, então a chave de assinatura **não** fica nos arquivos. Ela fica em dois segredos
do repositório (Settings → Secrets and variables → Actions):

- `ANDROID_KEYSTORE_BASE64`
- `ANDROID_KEYSTORE_PASSWORD`

Com eles, todo APK sai assinado com a mesma chave e as atualizações instalam por cima.
Sem eles, o APK é gerado mesmo assim, mas cada versão nova exige desinstalar a anterior.

## Pelo Android Studio (alternativa)

Abra a pasta `android/` no Android Studio, escreva o endereço do app em `android/gradle.properties`
(`appUrl=https://...`) e use **Build → Build App Bundle(s) / APK(s) → Build APK(s)**.

## Limitações conhecidas

- O botão **"Colar imagem (Ctrl+V)"** não funciona dentro de apps Android (o sistema não deixa a página
  ler imagens da área de transferência). No celular, use **Enviar imagens** / **Browse files**.
- Se o seu app no Streamlit Cloud for **privado com login do Google**, o Google bloqueia esse login dentro
  de apps. Deixe o app público (ele já tem login próprio) ou use login pelo GitHub/e-mail do Streamlit.
- Se o app do Streamlit estiver "dormindo", a primeira abertura mostra o botão para acordá-lo: toque nele
  e aguarde, como no navegador.
- O endereço pode ser trocado a qualquer momento: botão Voltar na tela inicial → **Trocar endereço do app**.
