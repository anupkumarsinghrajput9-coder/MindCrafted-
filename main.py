import os
import json
import time
import asyncio
import datetime
import requests
import edge_tts
from gtts import gTTS
from google import genai
from PIL import Image, ImageDraw, ImageFont
import numpy as np
from moviepy.editor import VideoFileClip, AudioFileClip, CompositeVideoClip, ImageClip, concatenate_videoclips
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

GEMINI_KEY = os.environ["GEMINI_API_KEY"].strip()
PIXABAY_KEY = os.environ["PIXABAY_API_KEY"].strip()
client = genai.Client(api_key=GEMINI_KEY)

history_file = "history.txt"
past_topics = open(history_file).read() if os.path.exists(history_file) else ""

prompt = f"""
You are a viral Indian YouTube Shorts & Instagram Reels creator specializing in Dark Psychology, Human Behavior, and Chanakya/Stoic Mindset in Hindi.
Pick a raw, gripping psychological fact or life truth NOT in this list: [{past_topics}].

STRICT VIRAL RULES:
1. THE 3-SECOND HOOK: The very first sentence MUST stop Indian viewers instantly (e.g., "कभी भी किसी को अपना अगला कदम मत बताओ, वरना..." or "एक ऐसा साइकोलॉजी ट्रिक जिससे लोग आपकी इज़्ज़त करने लगेंगे..."). NEVER start with "नमस्कार दोस्तों" or "आज हम बात करेंगे".
2. PACING & LENGTH: 85 to 105 words in natural spoken Hindi (Devanagari script), around 35-42 seconds. Short, punchy sentences. Zero brackets, asterisks, emojis, or hashtags.
3. HINGLISH CAPTIONS: Also provide the exact same script written in clean Roman Hinglish (English alphabet, e.g. "KABHI BHI KISI KO APNA AGLA KADAM MAT BATAO") so on-screen subtitles render crisply without font glitches.
4. VISUAL KEYWORDS: Give 3 distinct 2-word dark/cinematic English search keywords for Pixabay (e.g., "dark chess", "night city", "thinking man").

Respond strictly in JSON:
{{
  "topic": "short topic name",
  "title": "Catchy Hindi/Hinglish Viral Title under 65 chars #shorts #psychology #hindifacts",
  "description": "Engaging 2-line Hindi summary + #darkpsychology #psychologyfacts #hindishorts #mindcrafted #motivation",
  "script_hindi": "Full 95-word spoken Hindi script in Devanagari",
  "script_hinglish": "Exact same 95-word script in Roman Hinglish for on-screen subtitles",
  "keywords": ["dark chess", "night city", "silhouette man"]
}}
"""

response = None
models_to_try = ["gemini-2.5-flash-lite", "gemini-3-flash-preview", "gemini-3.5-flash-lite", "gemini-2.0-flash"]
for m in models_to_try:
    try:
        response = client.models.generate_content(model=m, contents=prompt)
        if response and response.text:
            break
    except Exception:
        time.sleep(3)

if not response or not response.text:
    raise RuntimeError("All Gemini models busy.")

clean_json = response.text.replace("```json", "").replace("```", "").strip()
data = json.loads(clean_json)

with open(history_file, "a") as f:
    f.write(data["topic"] + ", ")

async def make_audio():
    communicate = edge_tts.Communicate(data["script_hindi"], "hi-IN-MadhurNeural", rate="+8%", pitch="-3Hz")
    await communicate.save("voice.mp3")

try:
    asyncio.run(make_audio())
except Exception:
    tts = gTTS(text=data["script_hindi"], lang="hi", slow=False)
    tts.save("voice.mp3")

audio = AudioFileClip("voice.mp3")
duration = audio.duration

# Fetch HD clips from 3 keywords for fast 3.5-second cuts
pix_url = "".join(["https://", "pixabay", ".com/api/videos/"])
all_hits = []
for kw in data.get("keywords", ["dark chess", "night city", "silhouette"]):
    res = requests.get(f"{pix_url}?key={PIXABAY_KEY}&q={kw}&per_page=5").json()
    all_hits.extend(res.get("hits", []))

if len(all_hits) < 4:
    all_hits.extend(requests.get(f"{pix_url}?key={PIXABAY_KEY}&q=dark+moody&per_page=8").json().get("hits", []))

clips = []
total_vid_len = 0
idx = 0
cut_length = 3.5

while total_vid_len < duration and all_hits:
    hit = all_hits[idx % len(all_hits)]
    idx += 1
    vid_url = hit["videos"].get("large", hit["videos"]["medium"])["url"]
    fname = f"clip_{idx}.mp4"
    with open(fname, "wb") as f:
        f.write(requests.get(vid_url).content)
    clip = VideoFileClip(fname)
    sub_dur = min(cut_length, clip.duration, duration - total_vid_len)
    if sub_dur <= 0.5:
        break
    clip = clip.subclip(0, sub_dur).resize(height=1920)
    if clip.w > 1080:
        clip = clip.crop(x_center=clip.w / 2, width=1080)
    else:
        clip = clip.resize(width=1080)
    clip = clip.fl_image(lambda frame: (frame * 0.65).astype("uint8"))
    clips.append(clip)
    total_vid_len += sub_dur

base_video = concatenate_videoclips(clips, method="compose")

# Generate Dynamic Hinglish Captions (3 words at a time)
caption_source = data.get("script_hinglish", data["script_hindi"])
words = caption_source.split()
chunks = [" ".join(words[i:i+3]).upper() for i in range(0, len(words), 3)]
chunk_dur = duration / max(len(chunks), 1)

def make_caption_clip(text, start_t, dur_t, is_hook=False):
    img = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 76)
    except Exception:
        font = ImageFont.load_default()
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x, y = (1080 - tw) // 2, 920
    for dx in range(-5, 6):
        for dy in range(-5, 6):
            draw.text((x + dx, y + dy), text, font=font, fill=(0, 0, 0, 255))
    text_color = (255, 215, 0, 255) if is_hook else (255, 255, 255, 255)
    draw.text((x, y), text, font=font, fill=text_color)
    return ImageClip(np.array(img)).set_start(start_t).set_duration(dur_t)

caption_clips = [
    make_caption_clip(chunk, i * chunk_dur, chunk_dur, is_hook=(i < 2))
    for i, chunk in enumerate(chunks)
]

final_video = CompositeVideoClip([base_video] + caption_clips).set_audio(audio)
final_video.write_videofile("final_short.mp4", fps=24, codec="libx264", audio_codec="aac")

# 1. Upload to YouTube Shorts
creds = Credentials(
    token=None,
    refresh_token=os.environ["YT_REFRESH_TOKEN"].strip(),
    token_uri="".join(["https://", "oauth2.", "google", "apis.com", "/token"]),
    client_id=os.environ["YT_CLIENT_ID"].strip(),
    client_secret=os.environ["YT_CLIENT_SECRET"].strip()
)
youtube = build("youtube", "v3", credentials=creds)

tomorrow_ist = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=5, minutes=30) + datetime.timedelta(days=1)).replace(hour=18, minute=0, second=0)
publish_utc = (tomorrow_ist - datetime.timedelta(hours=5, minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ")

body = {
    "snippet": {
        "title": data["title"][:95],
        "description": data["description"],
        "categoryId": "27",
        "defaultLanguage": "hi",
        "defaultAudioLanguage": "hi"
    },
    "status": {
        "privacyStatus": "private",
        "publishAt": publish_utc,
        "selfDeclaredMadeForKids": False
    }
}

media = MediaFileUpload("final_short.mp4", chunksize=-1, resumable=True)
youtube.videos().insert(part="snippet,status", body=body, media_body=media).execute()
print("Success! Pro Hindi Short Scheduled for:", publish_utc)

# 2. Upload to Instagram Reels (Auto-shares to Facebook Page via Crossposting)
ig_id = os.environ.get("IG_ACCOUNT_ID", "").strip()
ig_token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
if ig_id and ig_token:
    try:
        catbox_url = "".join(["https://", "catbox", ".moe/user/api.php"])
        with open("final_short.mp4", "rb") as vf:
            vid_link = requests.post(catbox_url, data={"reqtype": "fileupload"}, files={"fileToUpload": vf}).text.strip()
        print("Catbox Video URL:", vid_link)
        graph_base = "".join(["https://", "graph.face", "book.com"])
        c_res = requests.post(f"{graph_base}{ig_id}/media", data={
            "media_type": "REELS",
            "video_url": vid_link,
            "caption": f"{data['title']}\n\n{data['description']}",
            "access_token": ig_token
        }).json()
        print("IG Container Response:", c_res)
        cid = c_res.get("id")
        if cid:
            for _ in range(12):
                time.sleep(10)
                st = requests.get(f"{graph_base}{cid}", params={"fields": "status_code", "access_token": ig_token}).json()
                print("IG Status:", st)
                if st.get("status_code") == "FINISHED":
                    break
            pub_res = requests.post(f"{graph_base}{ig_id}/media_publish", data={"creation_id": cid, "access_token": ig_token}).json()
            print("IG Publish Response:", pub_res)
    except Exception as e:
        print("IG Upload error:", e)
