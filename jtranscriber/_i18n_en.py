"""Traduções da interface: texto em português → inglês."""

EN = {
    # ---- captura de áudio
    "Captura do áudio do sistema não suportada neste SO; escolha um dispositivo de entrada.":
        "System audio capture is not supported on this OS; choose an input device.",
    "Ajudante de captura (jt_audiocap) não encontrado. Rode ./run.sh setup ou compile native/macos/jt_audiocap.swift.":
        "Capture helper (jt_audiocap) not found. Run ./run.sh setup or compile native/macos/jt_audiocap.swift.",
    "pyaudiowpatch não instalado": "pyaudiowpatch is not installed",
    "WASAPI não disponível neste sistema.": "WASAPI is not available on this system.",
    "Dispositivo não encontrado:": "Device not found:",
    "Dispositivo de loopback não encontrado para:": "Loopback device not found for:",
    "Sem permissão para capturar o áudio do sistema.\n\nAbra Ajustes do Sistema → Privacidade e Segurança → "
    "Gravação de Tela e Áudio do Sistema, habilite o Japanese Transcriber e reinicie o app.":
        "No permission to capture system audio.\n\nOpen System Settings → Privacy & Security → "
        "Screen & System Audio Recording, enable Japanese Transcriber and restart the app.",
    "Falha na captura de áudio do sistema:": "System audio capture failed:",
    "Áudio do sistema": "System audio",

    # ---- dicionário e downloads
    "Consultando versão do dicionário": "Checking dictionary version",
    "Baixando dicionário de palavras (JMdict)": "Downloading word dictionary (JMdict)",
    "Baixando dicionário de kanji (KANJIDIC2)": "Downloading kanji dictionary (KANJIDIC2)",
    "Criando índice do dicionário": "Building dictionary index",
    "Dicionário instalado": "Dictionary installed",
    "modelo de transcrição '{name}'": "transcription model '{name}'",
    "Baixando {label} — {done:.0f} de {total:.0f} MB": "Downloading {label} — {done:.0f} of {total:.0f} MB",
    "~620 MB, um único download que serve para todos os idiomas": "~620 MB, a single download for all languages",
    "tradutor NLLB-200": "NLLB-200 translator",

    # ---- motor
    "Ouvindo: {src} — toque um áudio em japonês.": "Listening: {src} — play some Japanese audio.",
    "Parado.": "Stopped.",
    "Carregando modelo de transcrição '{name}'…": "Loading transcription model '{name}'…",
    "Modelo carregado.": "Model loaded.",
    "Não foi possível carregar o modelo de transcrição:\n{msg}": "Could not load the transcription model:\n{msg}",
    "Erro ao iniciar captura de áudio:\n{msg}": "Error starting audio capture:\n{msg}",
    "Sessão reprocessada.": "Session reprocessed.",
    "⚠ Nenhum áudio está chegando da captura. Verifique a permissão de gravação de tela/áudio do sistema (veja o log).":
        "⚠ No audio is coming from the capture. Check the screen/system audio recording permission (see the log).",
    "Falha ao reprocessar a sessão (veja o log).": "Failed to reprocess the session (see the log).",
    "⚠ Recebendo áudio, mas só silêncio. O som está tocando? (No Mac, sem a permissão o áudio chega mudo.)":
        "⚠ Receiving audio, but only silence. Is sound playing? (On Mac, without permission the audio arrives muted.)",
    "GPU indisponível, usando CPU…": "GPU unavailable, using CPU…",
    "Ouvindo — áudio chegando.": "Listening — audio is coming in.",

    # ---- datas e sessões
    "Sessão %d/%m/%Y %H:%M": "Session %b %d, %Y %H:%M",
    "%d/%m/%Y %H:%M": "%b %d, %Y %H:%M",
    "%d/%m %H:%M": "%b %d %H:%M",

    # ---- opções de exibição
    "Japonês": "Japanese",
    "Kana": "Kana",
    "Romaji": "Romaji",
    "Tradução": "Translation",
    "Baixar tradutor…": "Download translator…",
    "  (baixar)": "  (download)",

    # ---- janela principal
    "Pronto.": "Ready.",
    "Nova": "New",
    "Criar uma nova sessão": "Create a new session",
    "Configurações": "Settings",
    "Alternar tema claro/escuro": "Toggle light/dark theme",
    "Nenhuma sessão": "No session",
    "Renomear sessão": "Rename session",
    "Tempo de áudio escutado": "Listened audio time",
    "Ouvir": "Listen",
    "Começar/parar de ouvir o áudio do computador (Ctrl+L)": "Start/stop listening to the computer's audio (Ctrl+L)",
    "Excluir sessão": "Delete session",
    "Reproduzir o áudio da sessão (Espaço)": "Play the session audio (Space)",
    "Velocidade de reprodução": "Playback speed",
    "Exibir:": "Show:",
    "O que aparece no texto da sessão": "What appears in the session text",
    "De onde vem o áudio": "Where the audio comes from",
    "Nível do áudio capturado — se ficar parado com som tocando, a captura não está recebendo áudio":
        "Captured audio level — if it stays still while sound is playing, the capture is not receiving audio",
    "Mostra a transcrição sobre qualquer janela enquanto ouve":
        "Shows the transcription over any window while listening",
    "Mostrar áudio no computador": "Show audio on computer",
    "Abre a pasta da sessão com o arquivo de áudio selecionado":
        "Opens the session folder with the audio file selected",
    "Reprocessar texto e tradução": "Reprocess text and translation",
    "Refaz a análise do texto desta sessão (palavras, kanji, romaji) e a tradução com o tradutor atual":
        "Redoes the text analysis of this session (words, kanji, romaji) and the translation with the current translator",
    "Baixar tradução": "Download translation",
    "A tradução para {lang} ainda não está instalada.\nBaixar agora? ({size}; apenas uma vez, funciona offline depois)":
        "Translation to {lang} is not installed yet.\nDownload now? ({size}; only once, works offline afterwards)",
    "Baixando tradução": "Downloading translation",
    "Reprocessando a sessão…": "Reprocessing the session…",
    "Nova sessão": "New session",
    "Nome da sessão:": "Session name:",
    "Renomear": "Rename",
    "Novo nome:": "New name:",
    "Excluir a sessão “{name}” com todo o texto e áudio?\nEsta ação não pode ser desfeita.":
        "Delete the session “{name}” with all its text and audio?\nThis cannot be undone.",
    "Erro.": "Error.",
    "Dicionário": "Dictionary",
    "Reiniciar o app agora para aplicar o novo idioma?": "Restart the app now to apply the new language?",
    "SESSÕES": "SESSIONS",
    "Clique numa palavra para ver o significado · clique no horário para ouvir daquele ponto · "
    "Ctrl+roda do mouse muda o tamanho do texto":
        "Click a word to see its meaning · click a timestamp to listen from there · Ctrl+mouse wheel changes text size",
    "Captura": "Capture",
    "Nível do áudio": "Audio level",
    "Legenda flutuante": "Floating subtitles",
    "O que aparece na legenda sobre as outras janelas:": "What the subtitles show over other windows:",
    "Áudio da sessão": "Session audio",
    "Clique em Ouvir para começar uma sessão.": "Click Listen to start a session.",
    "Esta sessão ainda não tem áudio gravado.": "This session has no recorded audio yet.",
    "Pare de ouvir antes de reprocessar esta sessão.": "Stop listening before reprocessing this session.",
    "Para escrever com kanji palavras transcritas em kana, o dicionário é necessário. Continuar mesmo assim?":
        "The dictionary is needed to write kana-transcribed words with kanji. Continue anyway?",
    "Excluir": "Delete",
    "Excluir todas as sessões": "Delete all sessions",
    "Esconder sessões": "Hide sessions",
    "Mostrar sessões": "Show sessions",
    "Esconder painel da direita": "Hide right panel",
    "Mostrar painel da direita": "Show right panel",
    "Expandir": "Expand",
    "Minimizar": "Minimize",
    "Pare de ouvir antes de excluir as sessões.": "Stop listening before deleting the sessions.",
    "Excluir todas as {n} sessões, com todo o texto e áudio?\nEsta ação não pode ser desfeita.":
        "Delete all {n} sessions, including all text and audio?\nThis action cannot be undone.",
    "Pare de ouvir antes de excluir esta sessão.": "Stop listening before deleting this session.",
    "Continuar gravando na sessão “{name}” ou criar uma nova?": "Keep recording in the session “{name}” or create a new one?",
    "Continuar esta": "Continue this one",
    "Cancelar": "Cancel",
    "Baixar modelo de transcrição": "Download transcription model",
    "Para transcrever, o modelo '{size}' precisa ser baixado (apenas uma vez).\nBaixar agora?":
        "To transcribe, the '{size}' model needs to be downloaded (only once).\nDownload now?",
    "Modelo de transcrição": "Transcription model",
    "Tradução para {langs} não instalada — escolha o idioma para baixar.":
        "Translation to {langs} is not installed — choose the language to download it.",
    "Parar": "Stop",
    "Preparando (carregando o modelo)…": "Preparing (loading the model)…",
    "O novo idioma será aplicado na próxima vez que o app abrir.": "The new language will be applied the next time the app opens.",
    "Gravando": "Recording",
    "Frases": "Sentences",
    "Não foi possível reproduzir o áudio:\n{msg}": "Could not play the audio:\n{msg}",
    "Dicionário instalado. Clique numa palavra.": "Dictionary installed. Click a word.",
    "Erro": "Error",
    "Falha ao baixar o dicionário:\n{msg}": "Failed to download the dictionary:\n{msg}",
    "palavras": "words",
    "Falha no download:\n{msg}": "Download failed:\n{msg}",
    "Falha ao baixar o modelo:\n{msg}": "Failed to download the model:\n{msg}",
    "Duração": "Duration",
    "Palavras": "Words",
    "Palavras em japonês": "Japanese words",
    "Pare de ouvir para reproduzir o áudio das sessões.": "Stop listening to play session audio.",
    "frases": "sentences",

    # ---- legenda flutuante
    "Legenda": "Subtitles",
    "Arraste para mover • canto inferior direito para redimensionar • roda do mouse para mudar o tamanho da fonte • "
    "duplo clique para ocultar":
        "Drag to move • bottom-right corner to resize • mouse wheel to change font size • double-click to hide",
    "Aguardando fala em japonês…": "Waiting for Japanese speech…",

    # ---- configurações
    "Idioma do app:": "App language:",
    "Tema:": "Theme:",
    "Geral": "General",
    "Modelo:": "Model:",
    "CPU": "CPU",
    "GPU NVIDIA (CUDA)": "NVIDIA GPU (CUDA)",
    "Processamento:": "Processing:",
    "Maior = mais preciso, porém mais lento.": "Higher = more accurate, but slower.",
    "Precisão (beam):": "Accuracy (beam):",
    "Mostrar texto provisório enquanto a frase ainda está sendo dita": "Show provisional text while the sentence is still being spoken",
    "Transcrição": "Transcription",
    "Baixar tradutor": "Download translator",
    "Remover tradutor": "Remove translator",
    "Baixar / atualizar dicionário": "Download / update dictionary",
    "Fonte da legenda flutuante:": "Floating subtitle font size:",
    "Opacidade do fundo da legenda:": "Subtitle background opacity:",
    "Fonte do texto da sessão:": "Session text font size:",
    "Recentralizar legenda flutuante": "Re-center floating subtitles",
    "Traz a legenda de volta para o centro, embaixo da tela principal":
        "Brings the subtitles back to the bottom center of the main screen",
    "Aparência": "Appearance",
    "Abrir pasta": "Open folder",
    "Abrir log (para diagnosticar problemas)": "Open log (to diagnose problems)",
    "Armazenamento": "Storage",
    "Salvar": "Save",
    "Baixando tradutor (~620 MB)": "Downloading translator (~620 MB)",
    "Automático (igual ao sistema)": "Automatic (same as system)",
    "Claro": "Light",
    "Escuro": "Dark",
    "A troca de idioma do app é aplicada ao reiniciar.": "Changing the app language takes effect after a restart.",
    "GPU Apple (Metal) — experimental, mais rápido": "Apple GPU (Metal) — experimental, faster",
    "O modelo é baixado automaticamente na primeira vez que você começa a ouvir.":
        "The model is downloaded automatically the first time you start listening.",
    "Idiomas disponíveis (escolha na legenda ou na sessão):": "Available languages (choose in the subtitles or the session):",
    "Sessões, modelos e dicionário ficam em:": "Sessions, models and dictionary are stored in:",
    "✅ Tradutor NLLB-200 instalado (offline). Traduz o japonês direto para qualquer idioma da lista.":
        "✅ NLLB-200 translator installed (offline). Translates Japanese directly into any language on the list.",
    "⬇️ Tradutor não instalado. Um único download (~620 MB) serve para todos os idiomas e depois funciona sem internet.":
        "⬇️ Translator not installed. A single download (~620 MB) covers all languages and then works without internet.",
    "Remover": "Remove",
    "Remover o tradutor? As traduções já salvas nas sessões continuam, mas novas traduções exigem baixá-lo de novo.":
        "Remove the translator? Translations already saved in sessions remain, but new ones require downloading it again.",
    "✅ Dicionário JMdict + KANJIDIC2 instalado.\nClique em qualquer palavra do texto para ver o significado.":
        "✅ JMdict + KANJIDIC2 dictionary installed.\nClick any word in the text to see its meaning.",
    "⬇️ Dicionário não instalado. Baixe-o para ver o significado das palavras e kanji ao clicar (≈25 MB para baixar).":
        "⬇️ Dictionary not installed. Download it to see the meaning of words and kanji when clicking (≈25 MB).",
    "Falha ao baixar:\n{msg}": "Download failed:\n{msg}",

    # ---- texto da sessão
    "ouvindo…": "listening…",
    "(tradução não instalada — escolha o idioma para baixar)": "(translation not installed — choose the language to download it)",

    # ---- popup do dicionário
    "Baixar dicionário (≈25 MB)": "Download dictionary (≈25 MB)",
    "forma de dicionário": "dictionary form",
    "Com kanji": "With kanji",
    "transcrito em kana como": "transcribed in kana as",
    "O dicionário offline ainda não foi baixado. Clique no botão abaixo para baixá-lo (uma única vez).":
        "The offline dictionary has not been downloaded yet. Click the button below to download it (only once).",
    "Nenhuma entrada encontrada no dicionário.": "No dictionary entry found.",
    "{n} traços": "{n} strokes",
    "série {n}": "grade {n}",
    "traduzindo para {lang}…": "translating into {lang}…",
    "significados em inglês — instale o tradutor para vê-los em {lang}":
        "meanings in English — install the translator to see them in {lang}",
    "substantivo": "noun",
    "verbo": "verb",
    "adjetivo -i": "i-adjective",
    "adjetivo -na": "na-adjective",
    "advérbio": "adverb",
    "partícula": "particle",
    "auxiliar": "auxiliary",
    "pronome": "pronoun",
    "conjunção": "conjunction",
    "interjeição": "interjection",
    "pré-nominal": "pre-noun adjectival",
    "prefixo": "prefix",
    "sufixo": "suffix",
    "pontuação": "punctuation",
    "símbolo": "symbol",

    # ---- modelos de transcrição
    "Tiny — muito rápido, menos preciso (~75 MB)": "Tiny — very fast, less accurate (~75 MB)",
    "Base — rápido (~145 MB)": "Base — fast (~145 MB)",
    "Small — equilibrado (~480 MB) [recomendado]": "Small — balanced (~480 MB) [recommended]",
    "Medium — mais preciso, mais lento (~1.5 GB)": "Medium — more accurate, slower (~1.5 GB)",
    "Large v3 Turbo — muito preciso (~1.6 GB, precisa de CPU/GPU forte)":
        "Large v3 Turbo — very accurate (~1.6 GB, needs a strong CPU/GPU)",
}
