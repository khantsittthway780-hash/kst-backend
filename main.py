from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
import yt_dlp
import whisper
import anthropic
import requests
import os
import uuid
import tempfile
import subprocess

app = Flask(__name__)
CORS(app)

ANTHROPIC_KEY = os.environ.get("ANTHROPIC_KEY", "")
ELEVEN_KEY = os.environ.get("ELEVEN_KEY", "")
ELEVEN_VOICE_ID = "EXAVITQu4vr4xnSDxMaL"

@app.route("/", methods=["GET"])
def home():
    return jsonify({"status": "KST Backend Running ✅"})

@app.route("/dub", methods=["POST"])
def dub_video():
    data = request.json
    url = data.get("url", "")
    if not url:
        return jsonify({"error": "URL မပါပါ"}), 400

    job_id = str(uuid.uuid4())[:8]
    tmpdir = tempfile.mkdtemp()

    try:
        # Step 1: Download audio from YouTube
        audio_path = os.path.join(tmpdir, f"{job_id}.mp3")
        video_path = os.path.join(tmpdir, f"{job_id}_video.mp4")

        ydl_opts_audio = {
            "format": "bestaudio/best",
            "outtmpl": os.path.join(tmpdir, f"{job_id}_audio.%(ext)s"),
            "postprocessors": [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
            }],
            "quiet": True,
        }
        ydl_opts_video = {
            "format": "bestvideo[height<=720]+bestaudio/best[height<=720]",
            "outtmpl": video_path,
            "quiet": True,
        }

        with yt_dlp.YoutubeDL(ydl_opts_audio) as ydl:
            ydl.download([url])

        with yt_dlp.YoutubeDL(ydl_opts_video) as ydl:
            ydl.download([url])

        audio_path = os.path.join(tmpdir, f"{job_id}_audio.mp3")

        # Step 2: Transcribe with Whisper
        model = whisper.load_model("base")
        result = model.transcribe(audio_path)
        original_text = result["text"]

        # Step 3: Translate to Myanmar with Claude
        client = anthropic.Anthropic(api_key=ANTHROPIC_KEY)
        message = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=4096,
            messages=[{
                "role": "user",
                "content": f"Translate the following text to natural Myanmar language. Return ONLY the translated text:\n\n{original_text}"
            }]
        )
        myanmar_text = message.content[0].text

        # Step 4: Generate Myanmar TTS with ElevenLabs
        tts_path = os.path.join(tmpdir, f"{job_id}_tts.mp3")
        tts_response = requests.post(
            f"https://api.elevenlabs.io/v1/text-to-speech/{ELEVEN_VOICE_ID}",
            headers={
                "Content-Type": "application/json",
                "xi-api-key": ELEVEN_KEY
            },
            json={
                "text": myanmar_text,
                "model_id": "eleven_multilingual_v2",
                "voice_settings": {"stability": 0.5, "similarity_boost": 0.75}
            }
        )
        with open(tts_path, "wb") as f:
            f.write(tts_response.content)

        # Step 5: Merge video + new audio with ffmpeg
        output_path = os.path.join(tmpdir, f"{job_id}_dubbed.mp4")
        subprocess.run([
            "ffmpeg", "-y",
            "-i", video_path,
            "-i", tts_path,
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-c:v", "copy",
            "-c:a", "aac",
            "-shortest",
            output_path
        ], check=True, capture_output=True)

        return send_file(
            output_path,
            mimetype="video/mp4",
            as_attachment=True,
            download_name="kst_dubbed.mp4"
        )

    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/transcript", methods=["POST"])
def get_transcript():
    data = request.json
    url = data.get("url", "")
    if not url:
        return jsonify({"error": "URL မပါပါ"}), 400

    job_id = str(uuid.uuid4())[:8]
    tmpdir = tempfile.mkdtemp()

    try:
        ydl_opts = {
            "format": "bestaudio/best",
            "outtmpl": os.path.join(tmpdir, f"{job_id}.%(ext)s"),
            "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3"}],
            "quiet": True,
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])

        audio_path = os.path.join(tmpdir, f"{job_id}.mp3")
        model = whisper.load_model("base")
        result = model.transcribe(audio_path)

        client = anthropic.Anthropic(api_key=ANTHROPIC_KEY)
        message = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=4096,
            messages=[{
                "role": "user",
                "content": f"Translate to Myanmar language. Return ONLY translated text:\n\n{result['text']}"
            }]
        )

        return jsonify({
            "original": result["text"],
            "myanmar": message.content[0].text,
            "segments": result.get("segments", [])
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
