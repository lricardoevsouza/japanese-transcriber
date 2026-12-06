# Japanese Transcriber

> **Status:** em desenvolvimento. A versão Windows foi implementada, porém ainda não foi testada em uma
> máquina Windows real.

Ouve o áudio do computador (vídeos, anime, podcasts, chamadas…) e transcreve o japonês em tempo real —
ou transcreve um **arquivo de áudio ou vídeo** que você anexar:

- **Japonês** (漢) · **Kana** (あ) · **Romaji** (A) · **Tradução** (ícone de tradução) — exiba qualquer combinação,
  com configurações **independentes** para a legenda flutuante (cartão "Legenda flutuante") e para o texto da
  sessão (chips "Exibir" acima do texto).
- Tradução **offline** direto do japonês (NLLB-200, ~620 MB, um download para ~50 idiomas na lista).
  O idioma padrão da tradução é o inglês; troque na caixa de idioma. Obs.: o português do NLLB tende ao de Portugal.
- Tradutor **LLM opcional** (só inglês e português): um modelo de linguagem local
  (llama.cpp) que traduz levando em conta as frases anteriores (quem fala, sujeito oculto, tom), com resultado bem
  mais natural que o NLLB, porém mais lento (~0,5–1 s por frase num Mac com chip Apple). Em Configurações → Tradução, escolha o tradutor no topo; com o LLM, escolha e baixe o modelo:
  **Hunyuan-MT 7B** (4,6 GB, recomendado), **Qwen3 8B** (5 GB) ou **Gemma 3 4B** (2,5 GB, leve). Trocar de
  tradutor não muda as traduções já feitas: para refazê-las, use **Reprocessar** na sessão; ao ouvir, a frase provisória continua com o NLLB (instantâneo). Com o LLM
  ativo, a escolha de idioma mostra só inglês e português, com um aviso de que traduzir para um idioma novo pode levar
  alguns minutos (voltar a um idioma já traduzido é instantâneo). Falas que
  o LLM não consegue traduzir (um nome solto, por exemplo) viram romaji ou ficam com o NLLB.
  No Windows, por enquanto, o tradutor LLM não vem instalado (o llama.cpp precisa ser compilado lá).
- **Legenda flutuante** sobre qualquer janela, enquanto você assiste.
- **Uma tarefa pesada por vez:** ouvir, transcrever um arquivo, reprocessar e traduzir uma sessão não rodam juntos
  (disputariam o processador/GPU e tudo ficaria lento). Enquanto uma roda, os botões que começariam outra e a troca
  de idioma ficam travados; navegar, ler e reproduzir sessões continua livre. A tarefa em andamento aparece num
  cartão na barra lateral (acima de "Excluir todas as sessões"), com o andamento, uma seta para abrir a sessão dela
  e, na tradução, um **X** para cancelar (o já traduzido fica salvo; reabrir a sessão continua de onde parou).
- **Três tipos de sessão** (escolhidos em **+ Nova**):
  - **Ouvir áudio** — transcreve em tempo real o que toca no computador (cartões *Captura*, *Legenda flutuante* e
    *Áudio da sessão* à direita). Depois, ao reproduzir o áudio gravado, a legenda flutuante acompanha a frase falada.
  - **Anexar áudio** — transcreve um arquivo inteiro (mp3, m4a, wav, flac, ogg…). O arquivo é anexado uma única vez:
    para usar outro, crie uma nova sessão.
    A **legenda flutuante** também está disponível: ao tocar o áudio da sessão, ela mostra a frase que está sendo
    falada, para acompanhar em outra janela.
  - **Anexar vídeo** — transcreve o áudio de um vídeo (mp4, mkv, mov, webm…) e o reproduz no próprio app: o vídeo
    ocupa o centro da janela e o texto fica à direita (~1/3 da tela), com a palavra falada destacada enquanto o
    vídeo toca. O vídeo é copiado para a pasta da sessão (o arquivo original não é alterado).
    Na barra de reprodução: **CC** liga a legenda desenhada sobre o vídeo, o botão ao lado liga a **legenda
    flutuante** acompanhando o vídeo, e o terceiro abre as opções da legenda (o que mostrar, idioma e tamanho).
    Ao lado do idioma ficam **Reprocessar** (refaz a análise do texto e a tradução) e o ícone de pasta, que abre a
    pasta da sessão com o vídeo selecionado. Se faltar espaço, os botões passam para a linha de baixo.
- A transcrição de arquivos aparece aos poucos, com barra de progresso; pode ser **pausada** e continuada depois
  (inclusive após fechar o app).
- **Sessões** salvas com texto + áudio, contador de tempo escutado e de palavras em japonês.
- Clique em qualquer palavra para ver **significado, leitura, conjugação e kanji** no idioma escolhido (JMdict/KANJIDIC2 offline).
- Aba **Vocabulário** (ao lado de **Transcrição**, em todos os tipos de sessão): cada palavra da sessão aparece uma vez,
  na forma de dicionário, com a quantidade de palavras diferentes, classe (verbo, substantivo, adjetivo…), nível do
  **JLPT** quando houver, kana, romaji e significado — usando as mesmas opções de "Exibir". Os menus **Categorias** e
  **JLPT** escolhem o que mostrar; a busca e o dicionário (clique na palavra) funcionam como na transcrição.
- O texto em japonês é exatamente o que o Whisper escreveu (o app não troca kana por kanji nem hiragana por katakana); **Reprocessar texto e tradução** refaz kana, romaji e tradução — em sessões antigas, também desfaz essas trocas feitas por versões anteriores.
- Reproduza o áudio da sessão com a **palavra falada destacada em tempo real**; clique no horário para ouvir daquele ponto.
  O botão **Mostrar áudio no computador** abre a pasta da sessão com o arquivo de áudio selecionado.
- Interface em **inglês (padrão) ou português** e tema **claro, escuro ou automático** (⚙ Configurações → Geral).

Feito para **macOS (13+)** e **Windows (10/11)** com as mesmas funcionalidades.

## Usando o executável

O executável é gerado com `./run.sh build` (macOS) ou pelo GitHub Actions (Windows e macOS — veja abaixo).

| Sistema | Como abrir |
|---|---|
| macOS | Descompacte `JapaneseTranscriber-macOS.zip` e arraste **Japanese Transcriber.app** para *Aplicativos*. Na 1ª vez: clique com o botão direito → **Abrir** (o app não é assinado pela Apple). |
| Windows | Descompacte `JapaneseTranscriber-Windows.zip` e execute `JapaneseTranscriber\JapaneseTranscriber.exe`. Se o SmartScreen avisar: **Mais informações → Executar assim mesmo**. |

**Primeiro uso**

1. Clique em **+ Nova**, marque **Ouvir áudio**, **Anexar áudio** ou **Anexar vídeo** e clique em **OK** (o nome pode ter até o tamanho que cabe na lista). Em *Ouvir áudio*, clique em
   **Ouvir** (cartão "Captura"); nos outros, clique em **Anexar áudio** (cartão "Arquivo de áudio") ou **Escolher vídeo…** (no vídeo, também dá para arrastá-lo para a janela).
   Na primeira vez o app baixa o modelo de transcrição, com barra de progresso (*small* ≈ 480 MB).
2. **macOS:** o sistema pede a permissão **Gravação de Tela e Áudio do Sistema** — permita e reabra o app.
   (Com a tela bloqueada, o app usa a captura via Core Audio, que pede a permissão *Gravação de Áudio do Sistema*.)
3. Escolha o idioma da tradução na barra — se o tradutor não estiver instalado, o app oferece o download (~620 MB, uma vez).
4. Clique numa palavra: na 1ª vez, o app oferece baixar o dicionário (~25 MB).

Tudo fica em: macOS `~/Library/Application Support/JapaneseTranscriber` · Windows `%LOCALAPPDATA%\JapaneseTranscriber`
(também acessível em ⚙ Configurações → Armazenamento).

**Dicas**

- Modelos: *small* é o equilíbrio padrão; *medium* / *large-v3-turbo* são mais precisos, mas exigem uma máquina mais forte. No Windows com placa NVIDIA, escolha *GPU (CUDA)*; em Mac Apple Silicon, *GPU Apple (Metal)*.
- Em vez do áudio do sistema, dá para escolher qualquer microfone ou dispositivo de entrada (ex.: BlackHole, VB-Cable) na lista do cartão "Captura".
- Legenda flutuante: arraste para mover, canto inferior direito para redimensionar (ela fica fixa onde você deixar), roda do mouse para o tamanho da fonte, duplo clique para ocultar. Se ela sumir, use ⚙ → Aparência → Recentralizar legenda.
- Ctrl + roda do mouse muda o tamanho do texto da sessão; Espaço toca/pausa (a reprodução fica bloqueada
  enquanto o app está gravando).
- A lupa ao lado de "Exibir" (⌘F / Ctrl+F) abre a busca no texto da sessão (japonês, kana, romaji e tradução):
  mostra quantos resultados há, Enter vai para o próximo, Shift+Enter volta e Esc fecha. Na aba Vocabulário,
  a mesma lupa busca nas palavras e nos significados.
- No Vocabulário, os significados vêm do dicionário offline (em inglês) e são traduzidos para o idioma escolhido
  na primeira vez que a aba é aberta (em sessões longas leva cerca de 1 minuto; depois fica em cache).
- O ícone ao lado de cada sessão na lista mostra o tipo (microfone, arquivo de áudio ou vídeo).
- Arraste as sessões na lista para reordená-las (a ordem fica salva; sessões novas entram no topo).
- **Grupos (pastas)**: o ícone de pasta ao lado de **+ Nova** cria um grupo. Arraste sessões para debaixo do
  grupo ou use o clique direito → **Mover para grupo** / **Tirar do grupo**. Clique no grupo para recolher ou
  expandir; passe o mouse para renomear ou excluir (ao excluir, escolha se as sessões de dentro também são
  apagadas ou só saem do grupo).
- Para renomear ou excluir uma sessão, passe o mouse sobre ela na lista. Para apagar todas, use **Excluir todas as sessões** no rodapé da lista.
- Os ícones de painel ao lado do título escondem a lista de sessões (⌘B / Ctrl+B) e o painel da direita
  (⌘⌥B / Ctrl+Alt+B); a seta de cada cartão da direita o minimiza.

## Rodando e gerando o executável — `run.sh`

Tudo é centralizado no `run.sh` (macOS/Linux). Ele cria o ambiente Python, instala as dependências
e compila o ajudante de áudio **somente quando necessário**.

```bash
./run.sh              # prepara o ambiente se preciso e abre o app
./run.sh debug        # abre com log detalhado no terminal
./run.sh selftest     # verifica se todos os componentes funcionam
./run.sh log          # acompanha o log do app em tempo real
./run.sh setup        # reinstala dependências e recompila o ajudante
./run.sh build        # gera dist/Japanese Transcriber.app
./run.sh build zip    # gera o .app e também dist/JapaneseTranscriber-macOS.zip para distribuir
./run.sh clean        # apaga build/ e dist/
./run.sh reset-env    # recria o .venv do zero
```

**Assinatura no macOS:** o `./run.sh build` assina o app com um certificado local fixo, criado na primeira vez
num chaveiro separado (`~/Library/Keychains/jtranscriber-signing.keychain-db`, com senha aleatória guardada no
Chaveiro de login). Assim a permissão de *Gravação de Tela e Áudio do Sistema* continua valendo após novos builds.
Não é um certificado da Apple: para distribuir publicamente sem avisos é preciso um Developer ID.

Requisitos para rodar a partir do código: Python 3.10+ e, no macOS, as Command Line Tools
(`xcode-select --install`). Ao rodar pelo terminal, a permissão de **Gravação de Tela e Áudio do Sistema**
deve ser dada ao app do terminal (Terminal, iTerm ou VS Code), que depois precisa ser reaberto.

**Windows:** `scripts\build_windows.bat` gera `dist\JapaneseTranscriber\JapaneseTranscriber.exe` (o executável
de cada sistema precisa ser gerado naquele sistema). Sem uma máquina Windows, rode o workflow
**Build executables** (`.github/workflows/build.yml`) no GitHub Actions: ele gera os zips de Windows e macOS.

**Problemas?** O log fica em `logs/app.log` dentro da pasta de dados (⚙ Configurações → Armazenamento → Abrir log).
O medidor verde do cartão "Captura" (**Nível do áudio**) mostra se o áudio está chegando.

## Como funciona

Arquivos anexados: o áudio é extraído com PyAV (FFmpeg), dividido em trechos de até ~20 s cortados no meio das
pausas (Silero VAD) — os trechos cobrem o áudio inteiro, sem descartar nada que o detector não reconheça como fala —
e passa pela mesma transcrição (sem o filtro de voz interno do Whisper, que cortava falas com música ao fundo;
quando o Whisper não pontua, as frases são separadas nas pausas entre palavras), análise e tradução; o vídeo é
reproduzido com Qt Multimedia.

```
áudio do sistema ──► segmentação por pausas ──► Whisper (faster-whisper) ──► frases com tempo por palavra
 macOS: ScreenCaptureKit / Core Audio Tap         texto provisório a cada ~1 s      │
 Windows: WASAPI loopback                                                          ▼
                                     fugashi + UniDic (kana, lema) · cutlet (romaji) · NLLB-200/CTranslate2 (tradução)
                                                                                   │
                                   sessão: meta.json + segments.jsonl + audio.wav  ◄┘──► interface + legenda
```

| Pasta | Conteúdo |
|---|---|
| `jtranscriber/engine.py` | captura → segmentação → transcrição → tradução (threads) |
| `jtranscriber/audio/` | captura por SO, WAV contínuo, reprodutor, extração do áudio de arquivos (`decode.py`) |
| `jtranscriber/japanese.py` | tokenização, kana, romaji, alinhamento de tempo |
| `jtranscriber/translation.py` | tradutores: NLLB-200 (CTranslate2) e LLM opcional (llama.cpp, com contexto) |
| `jtranscriber/dictionary.py` | JMdict + KANJIDIC2 → SQLite |
| `jtranscriber/sessions.py` | sessões em disco |
| `jtranscriber/vocabulary.py`, `ui/vocab_view.py` | aba Vocabulário: palavras diferentes, classe, nível JLPT (`assets/jlpt.tsv`) e significado |
| `jtranscriber/ui/` | janela principal, texto clicável, legenda, popup, configurações |
| `jtranscriber/ui/media_widgets.py` | escolha do tipo de sessão, área e reprodutor de vídeo, progresso da transcrição |
| `jtranscriber/ui/theme.py`, `icons.py` | tema claro/escuro (cores e folha de estilo) e ícones |
| `jtranscriber/i18n.py`, `_i18n_en.py` | idioma da interface (português / inglês) |
| `native/macos/jt_audiocap.swift` | ajudante de captura do áudio do sistema no macOS |

Ao ouvir, silêncios longos não são gravados: o contador de tempo mostra o áudio realmente escutado. Em arquivos
anexados o áudio é guardado inteiro, para os tempos do texto baterem com o vídeo.

## Créditos e licenças de terceiros

O app baixa estes componentes na primeira vez que são usados; cada um tem sua própria licença:

| Componente | Uso | Licença |
|---|---|---|
| [Whisper](https://github.com/openai/whisper) via [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | transcrição | MIT |
| [NLLB-200](https://huggingface.co/facebook/nllb-200-distilled-600M) (Meta) | tradução | **CC-BY-NC 4.0 — uso não comercial** |
| [llama.cpp](https://github.com/ggml-org/llama.cpp) via [llama-cpp-python](https://github.com/abetlen/llama-cpp-python) | tradutor LLM (opcional) | MIT |
| [Hunyuan-MT 7B](https://huggingface.co/tencent/Hunyuan-MT-7B) (Tencent) | tradutor LLM (opcional) | Tencent Hunyuan Community License (não vale na UE, Reino Unido e Coreia do Sul) |
| [Qwen3 8B](https://huggingface.co/Qwen/Qwen3-8B) (Alibaba) | tradutor LLM (opcional) | Apache 2.0 |
| [Gemma 3 4B](https://huggingface.co/google/gemma-3-4b-it) (Google) | tradutor LLM (opcional) | Gemma Terms of Use |
| [JMdict / KANJIDIC2](https://www.edrdg.org/) via [jmdict-simplified](https://github.com/scriptin/jmdict-simplified) | dicionário | CC BY-SA 4.0 (EDRDG) |
| [UniDic](https://clrd.ninjal.ac.jp/unidic/) (unidic-lite) + [fugashi](https://github.com/polm/fugashi) | análise do japonês | BSD / MIT |
| [cutlet](https://github.com/polm/cutlet) | romaji | MIT |
| Listas do JLPT de [open-anki-jlpt-decks](https://github.com/jamsinclair/open-anki-jlpt-decks), baseadas nas de [Jonathan Waller (tanos.co.uk)](https://www.tanos.co.uk/jlpt/) — incluídas no app em `assets/jlpt.tsv` (gerado por `scripts/make_jlpt.py`) | nível JLPT das palavras | MIT / CC BY |
| [Qt for Python (PySide6)](https://doc.qt.io/qtforpython/) + Qt Multimedia | interface e reprodução de vídeo | LGPL v3 |
| [PyAV](https://github.com/PyAV-Org/PyAV) / [FFmpeg](https://ffmpeg.org/) | extração do áudio de arquivos | BSD / LGPL |
