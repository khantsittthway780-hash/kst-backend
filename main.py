from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
import yt_dlp
import whisper
import anthropic
import requests
import os, uuid, tempfile, subprocess

app = Flask(__name__)
CORS(app)

ANTHROPIC_KEY = os.environ.get("ANTHROPIC_KEY","")
ELEVEN_KEY = os.environ.get("ELEVEN_KEY","")
VOICE_ID = "EXAVITQu4vr4xnSDxMaL"

@app.route("/")
def home():
    return jsonify({"status":"KST Backend Running"})

@app.route("/dub", methods=["POST"])
def dub():
    url = request.json.get("url","")
    if not url: return jsonify({"error":"URL မပါ"}),400
    jid = str(uuid.uuid4())[:8]
    tmp = tempfile.mkdtemp()
    try:
        with yt_dlp.YoutubeDL({"format":"bestaudio","outtmpl":f"{tmp}/{jid}.%(ext)s","postprocessors":[{"key":"FFmpegExtractAudio","preferredcodec":"mp3"}],"quiet":True}) as y:
            y.download([url])
        with yt_dlp.YoutubeDL({"format":"bestvideo[height<=720]+bestaudio","outtmpl":f"{tmp}/{jid}_v.mp4","quiet":True}) as y:
            y.download([url])
        txt = whisper.load_model("base").transcribe(f"{tmp}/{jid}.mp3")["text"]
        cl = anthropic.Anthropic(api_key=ANTHROPIC_KEY)
        my = cl.messages.create(model="claude-sonnet-4-20250514",max_tokens=4096,messages=[{"role":"user","content":f"Translate to Myanmar, return ONLY translation:\n{txt}"}]).content[0].text
        r = requests.post(f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE_ID}",headers={"Content-Type":"application/json","xi-api-key":ELEVEN_KEY},json={"text":my,"model_id":"eleven_multilingual_v2","voice_settings":{"stability":0.5,"similarity_boost":0.75}})
        open(f"{tmp}/tts.mp3","wb").write(r.content)
        subprocess.run(["ffmpeg","-y","-i",f"{tmp}/{jid}_v.mp4","-i",f"{tmp}/tts.mp3","-map","0:v:0","-map","1:a:0","-c:v","copy","-c:a","aac","-shortest",f"{tmp}/out.mp4"],check=True,capture_output=True)
        return send_file(f"{tmp}/out.mp4",mimetype="video/mp4",as_attachment=True,download_name="kst_dubbed.mp4")
    except Exception as e:
        return jsonify({"error":str(e)}),500

if __name__=="__main__":
    app.run(host="0.0.0.0",port=int(os.environ.get("PORT",5000)))
