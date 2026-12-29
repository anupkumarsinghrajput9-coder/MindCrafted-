import os
import json
import time
import asyncio
import datetime
import requests
import edge_tts
from gtts import gTTS
from google import genai
from moviepy.editor import VideoFileClip, AudioFileClip, concatenate_videoclips
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

GEMINI_KEY = os.environ["GEMINI_API_KEY"]
PIXABAY_KEY = os.environ["PIXABAY_API_KEY"]
client = genai.Client(api_key=GEMINI_KEY)

history_file = "long_history.txt"
past_topics = open(history_file).read() if os.path.exists(history_file) else ""

prompt = f"""
तुम भारत के नंबर-1 वायरल Hindi Psychology YouTube क्रिएटर हो।
तुम्हारा काम एक ऐसा गहरा और दिलचस्प 'Human Psychology या Dark Psychology' विषय चुनना है जो इस लिस्ट में न हो: [{past_topics}].

नियम (Rules):
1. लंबाई: स्क्रिप्ट लगभग 4.5 से 5.5 मिनट (करीब 650 से 750 शब्द) की होनी चाहिए, जिसमें कम से कम 5 अलग-अलग मनोवैज्ञानिक बिंदु (Points) विस्तार से समझाए गए हों।
2. शुरुआत (Hook): पहले 15 सेकंड में ऐसा सवाल या उदाहरण दो कि दर्शक पूरा वीडियो देखने के लिए रुक जाए।
3. भाषा: सरल, प्रभावशाली और रहस्यमयी हिंदी/हिंग्लिश। कोई ब्रैकेट, स्टार या इमोजी न लिखें—सिर्फ़ बोलने वाली स्क्रिप्ट लिखें।
4. विज़ुअल कीवर्ड: Pixabay से चौड़े HD वीडियो खोजने के लिए 2 शब्दों का English कीवर्ड दें।

सिर्फ़ नीचे दिए गए JSON फॉर्मेट में जवाब दें:
{{
  "topic": "टॉपिक का छोटा नाम",
  "title": "क्लिक करने योग्य YouTube टाइटल (80 अक्षर से कम) | Hindi Psychology",
  "description": "वीडियो का विस्तृत विवरण, मुख्य बिंदु, और 6 वायरल हैशटैग्स",
  "script": "पूरी 700 शब्दों की बोलने वाली स्क्रिप्ट बिना किसी चिह्न के",
  "search_keyword": "dark psychology brain"
}}
"""

response = None
models_to_try = ["gemini-2.5-flash-lite", "gemini-3-flash-preview", "gemini-3.5-flash-lite", "gemini-2.0-flash"]
for m in models_to_try:
    try:
        print("Trying model:", m)
        response = client.models.generate_content(model=m, contents=prompt)
        if response and response.text:
            break
    except Exception as e:
        print(f"Model {m} failed:", e)
        time.sleep(3)

if not response or not response.text:
    raise RuntimeError("All Gemini models busy.")

clean_json = response.text.replace("```json", "").replace("```", "").strip()
data = json.loads(clean_json)

with open(history_file, "a") as f:
    f.write(data["topic"] + ", ")

async def make_audio():
    communicate = edge_tts.Communicate(data["script"], "hi-IN-MadhurNeural", rate="+10%", pitch="-2Hz")
    await communicate.save("long_voice.mp3")

try:
    asyncio.run(make_audio())
except Exception:
    tts = gTTS(text=data["script"], lang="hi", slow=False)
    tts.save("long_voice.mp3")

audio = AudioFileClip("long_voice.mp3")
duration = audio.duration

pix_url = "".join(["https://", "pixabay", ".com/api/videos/"])
res = requests.get(f"{pix_url}?key={PIXABAY_KEY}&q={data['search_keyword']}&per_page=15").json()
hits = res.get("hits", [])
if len(hits) < 5:
    hits += requests.get(f"{pix_url}?key={PIXABAY_KEY}&q=abstract+dark+background&per_page=15").json().get("hits", [])

clips = []
total_vid_len = 0
idx = 0
while total_vid_len < duration and hits:
    hit = hits[idx % len(hits)]
    idx += 1
    vid_url = hit["videos"]["medium"]["url"]
    fname = f"lclip_{idx}.mp4"
    with open(fname, "wb") as f:
        f.write(requests.get(vid_url).content)
    clip = VideoFileClip(fname).resize(width=1920)
    if clip.h > 1080:
        clip = clip.crop(y_center=clip.h / 2, height=1080)
    else:
        clip = clip.resize(height=1080)
    clips.append(clip)
    total_vid_len += clip.duration

base_video = concatenate_videoclips(clips, method="compose")
if base_video.duration > duration:
    base_video = base_video.subclip(0, duration)

final_video = base_video.set_audio(audio)
final_video.write_videofile("final_long.mp4", fps=24, codec="libx264", audio_codec="aac")

creds = Credentials(
    token=None,
    refresh_token=os.environ["YT_REFRESH_TOKEN"],
    token_uri="".join(["https://", "oauth2.", "google", "apis.com", "/token"]),
    client_id=os.environ["YT_CLIENT_ID"],
    client_secret=os.environ["YT_CLIENT_SECRET"]
)
youtube = build("youtube", "v3", credentials=creds)

tomorrow_utc = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1)).replace(hour=12, minute=30, second=0)
publish_time = tomorrow_utc.strftime("%Y-%m-%dT%H:%M:%SZ")

body = {
    "snippet": {
        "title": data["title"][:95],
        "description": data["description"],
        "categoryId": "27"
    },
    "status": {
        "privacyStatus": "private",
        "publishAt": publish_time,
        "selfDeclaredMadeForKids": False
    }
}

media = MediaFileUpload("final_long.mp4", chunksize=-1, resumable=True)
youtube.videos().insert(part="snippet,status", body=body, media_body=media).execute()
print("Success! Long Video Scheduled for:", publish_time)
