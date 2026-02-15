import os
import re
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

YOUTUBE_REGEX = re.compile(
    r"^(https?://)?(www\.)?(youtube\.com/watch\?v=|youtu\.be/)[A-Za-z0-9_-]{6,}.*$"
)


def run_command(command: list[str], cwd: Path | None = None) -> str:
    process = subprocess.run(
        command,
        cwd=str(cwd) if cwd else None,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        check=False,
    )
    if process.returncode != 0:
        raise RuntimeError(process.stdout)
    return process.stdout


def ensure_tool_exists(tool: str) -> None:
    if shutil.which(tool) is None:
        raise RuntimeError(f"Hiányzó függőség: '{tool}'. Telepítsd, majd próbáld újra.")


def get_duration_seconds(media_file: Path) -> float:
    output = run_command(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(media_file),
        ]
    )
    return float(output.strip())


def download_youtube_video(youtube_url: str, work_dir: Path) -> Path:
    output_template = work_dir / "source.%(ext)s"
    run_command(
        [
            "yt-dlp",
            "-f",
            "bestvideo+bestaudio/best",
            "--merge-output-format",
            "mp4",
            "-o",
            str(output_template),
            youtube_url,
        ]
    )
    candidates = list(work_dir.glob("source.*"))
    if not candidates:
        raise RuntimeError("Nem sikerült letölteni a YouTube videót.")

    candidates.sort(key=lambda x: x.stat().st_mtime, reverse=True)
    return candidates[0]


def extract_audio(video_file: Path, output_file: Path) -> None:
    run_command(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(video_file),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "pcm_s16le",
            str(output_file),
        ]
    )


def transcribe_audio(client: OpenAI, audio_file: Path) -> str:
    with open(audio_file, "rb") as f:
        transcript = client.audio.transcriptions.create(
            model="whisper-1",
            file=f,
            response_format="text",
        )
    return transcript.strip()


def translate_to_hungarian(client: OpenAI, source_text: str) -> str:
    prompt = (
        "Fordítsd le magyarra természetes, szinkronra alkalmas stílusban. "
        "Maradjon hű a jelentéshez, de legyen beszélhető.\n\n"
        f"Forrásszöveg:\n{source_text}"
    )
    response = client.responses.create(
        model="gpt-4o-mini",
        input=prompt,
        temperature=0.2,
    )
    return response.output_text.strip()


def generate_hungarian_voice(client: OpenAI, hu_text: str, output_audio: Path) -> None:
    with client.audio.speech.with_streaming_response.create(
        model="gpt-4o-mini-tts",
        voice="alloy",
        input=hu_text,
        format="mp3",
    ) as response:
        response.stream_to_file(output_audio)


def stretch_audio_to_match_duration(input_audio: Path, target_seconds: float, output_audio: Path) -> None:
    current_duration = get_duration_seconds(input_audio)
    if current_duration <= 0.1:
        raise RuntimeError("A generált hang túl rövid.")

    speed_factor = current_duration / target_seconds
    if speed_factor < 0.5:
        speed_factor = 0.5
    if speed_factor > 2.0:
        speed_factor = 2.0

    run_command(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(input_audio),
            "-filter:a",
            f"atempo={speed_factor:.4f}",
            str(output_audio),
        ]
    )


def merge_video_with_new_audio(source_video: Path, hungarian_audio: Path, output_video: Path) -> None:
    run_command(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(source_video),
            "-i",
            str(hungarian_audio),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-shortest",
            str(output_video),
        ]
    )


def process_video(youtube_url: str) -> tuple[Path, Path, str]:
    ensure_tool_exists("ffmpeg")
    ensure_tool_exists("ffprobe")
    ensure_tool_exists("yt-dlp")

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("Az OPENAI_API_KEY nincs beállítva.")

    client = OpenAI(api_key=api_key)

    temp_dir = Path(tempfile.mkdtemp(prefix="yt-hu-dub-"))
    run_dir = temp_dir / datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)

    source_video = download_youtube_video(youtube_url, run_dir)
    source_audio = run_dir / "source_audio.wav"
    extract_audio(source_video, source_audio)

    source_text = transcribe_audio(client, source_audio)
    hu_text = translate_to_hungarian(client, source_text)

    hu_raw_audio = run_dir / "hungarian_raw.mp3"
    generate_hungarian_voice(client, hu_text, hu_raw_audio)

    source_duration = get_duration_seconds(source_video)
    hu_matched_audio = run_dir / "hungarian_matched.mp3"
    stretch_audio_to_match_duration(hu_raw_audio, source_duration, hu_matched_audio)

    output_video = run_dir / "hungarian_dub.mp4"
    merge_video_with_new_audio(source_video, hu_matched_audio, output_video)

    transcript_file = run_dir / "hungarian_script.txt"
    transcript_file.write_text(hu_text, encoding="utf-8")

    return output_video, transcript_file, str(run_dir)


st.set_page_config(page_title="YouTube magyar szinkron készítő", page_icon="🎬", layout="centered")
st.title("🎬 YouTube magyar szinkron (1 kattintás)")
st.write(
    "Illeszd be a YouTube-linket, és az alkalmazás elkészíti a magyar szinkronos videót. "
    "(OpenAI API-kulcs szükséges.)"
)

youtube_url = st.text_input("YouTube videó link", placeholder="https://www.youtube.com/watch?v=...")
start = st.button("Magyar szinkron készítése", type="primary")

if start:
    if not youtube_url or not YOUTUBE_REGEX.match(youtube_url):
        st.error("Adj meg egy érvényes YouTube-linket.")
    else:
        with st.spinner("Feldolgozás folyamatban... ez néhány perc is lehet."):
            try:
                output_video, transcript_file, out_dir = process_video(youtube_url)
                st.success("Kész! Letölthető a magyar szinkronos videó.")

                with open(output_video, "rb") as vf:
                    st.download_button(
                        label="⬇️ Magyar szinkronos videó letöltése",
                        data=vf,
                        file_name=output_video.name,
                        mime="video/mp4",
                    )

                with open(transcript_file, "rb") as tf:
                    st.download_button(
                        label="⬇️ Magyar szöveg letöltése",
                        data=tf,
                        file_name=transcript_file.name,
                        mime="text/plain",
                    )

                st.caption(f"Kimeneti mappa: {out_dir}")
            except Exception as exc:
                st.error(f"Hiba történt: {exc}")
