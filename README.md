# Senior-English-App

Használható, egykattintásos Streamlit alkalmazás YouTube videók magyar szinkronjának elkészítésére.

## Mit tud?
- YouTube linkből letölti a videót.
- Kinyeri a hangot, átírja (Whisper).
- Magyarra fordítja a szöveget.
- Magyar TTS hangsávot készít.
- A hangsávot a videó hosszához igazítja, majd összefűzi a videóval.
- Letölthető `.mp4` szinkronos videót ad.

## Követelmények
- Python 3.10+
- `ffmpeg` és `ffprobe`
- `yt-dlp`
- OpenAI API kulcs

## Telepítés
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Állítsd be az OpenAI kulcsot:
```bash
export OPENAI_API_KEY="sk-..."
```

## Futtatás
```bash
streamlit run app.py
```

Majd a böngészőben:
1. Illeszd be a YouTube-linket.
2. Kattints a **Magyar szinkron készítése** gombra.
3. Töltsd le a kész videót.

## Fontos megjegyzés
- A modell által készített szinkron időzítése közelítő illesztésű (`atempo`), nem profi stúdiószintű lip-sync.
- Bizonyos videók jogi/hozzáférési okokból nem tölthetők le.
