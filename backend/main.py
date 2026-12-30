import io
import os
import tempfile
import zipfile
import subprocess
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

TARGET_SR = 44100
MAX_PART_SECONDS = 239
MAX_UPLOAD_BYTES = 100 * 1024 * 1024

app = FastAPI(title="MP3 Slow + Low Converter API")

# The browser frontend is hosted separately on Netlify.
# For an initial deployment this permits cross-origin requests.
# You can restrict this to your Netlify URL later.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


@app.get("/")
def home():
    return {"message": "MP3 Slow + Low Converter API is running"}


@app.get("/api/health")
def health():
    return {"status": "ok"}


def encode_mp3(audio: np.ndarray, sr: int, bitrate: str, output_path: str) -> None:
    peak = float(np.max(np.abs(audio))) if audio.size else 0.0
    if peak > 0.999:
        audio = audio * (0.999 / peak)

    audio_for_sf = audio[0] if audio.shape[0] == 1 else audio.T
    wav_path = output_path + ".wav"
    sf.write(wav_path, audio_for_sf, sr, subtype="PCM_24")

    command = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", wav_path, "-codec:a", "libmp3lame",
        "-b:a", bitrate, "-ar", str(sr), output_path,
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=600)
    finally:
        try:
            os.remove(wav_path)
        except OSError:
            pass

    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "MP3 encoding failed.")


@app.post("/api/process")
async def process_audio(
    file: UploadFile = File(...),
    speed: float = Form(0.30),
    pitch: int = Form(-12),
    split_enabled: bool = Form(True),
    part_seconds: int = Form(90),
    bitrate: str = Form("320k"),
):
    if not file.filename or not file.filename.lower().endswith(".mp3"):
        raise HTTPException(status_code=400, detail="Please upload an MP3 file.")
    if not 0.10 <= speed <= 1.00:
        raise HTTPException(status_code=400, detail="Speed must be between 0.10 and 1.00.")
    if not -24 <= pitch <= 0:
        raise HTTPException(status_code=400, detail="Pitch must be between -24 and 0 semitones.")
    if part_seconds not in [30, 60, 90, 120, 150, 180, 239]:
        raise HTTPException(status_code=400, detail="Invalid part length.")
    if bitrate not in ["320k", "256k", "192k"]:
        raise HTTPException(status_code=400, detail="Invalid MP3 bitrate.")

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="The file is larger than the 100 MB upload limit.")

    try:
        with tempfile.TemporaryDirectory() as td:
            src = os.path.join(td, "input.mp3")
            with open(src, "wb") as stream:
                stream.write(raw_bytes)

            y, sr = librosa.load(src, sr=TARGET_SR, mono=False)
            if y.ndim == 1:
                y = y[np.newaxis, :]

            pitched = librosa.effects.pitch_shift(y=y, sr=sr, n_steps=float(pitch))
            stretched = librosa.effects.time_stretch(y=pitched, rate=float(speed))

            total_samples = stretched.shape[-1]
            total_duration = total_samples / sr
            chunk_seconds = min(int(part_seconds), MAX_PART_SECONDS) if split_enabled else MAX_PART_SECONDS
            chunk_samples = chunk_seconds * sr
            chunks = [
                stretched[..., start:min(start + chunk_samples, total_samples)]
                for start in range(0, total_samples, chunk_samples)
            ] or [stretched]

            stem = Path(file.filename).stem
            output_files = []
            for index, chunk in enumerate(chunks, start=1):
                # Hard ceiling: no exported MP3 exceeds 3:59.
                chunk = chunk[..., :MAX_PART_SECONDS * sr]
                name = f"{stem}_part_{index:02d}.mp3"
                output_path = os.path.join(td, name)
                encode_mp3(chunk, sr, bitrate, output_path)
                with open(output_path, "rb") as stream:
                    output_files.append((name, stream.read()))

            archive = io.BytesIO()
            with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
                for name, data in output_files:
                    zf.writestr(name, data)

        safe_stem = Path(file.filename).stem.replace('"', "")
        headers = {
            "Content-Disposition": f'attachment; filename="{safe_stem}_parts.zip"',
            "X-Processed-Duration-Seconds": str(round(total_duration, 2)),
            "X-Part-Count": str(len(output_files)),
        }
        return Response(
            content=archive.getvalue(),
            media_type="application/zip",
            headers=headers,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Processing failed: {str(exc)[:500]}") from exc
