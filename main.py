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

history_file = "history.txt"
past_topics = open(history_file).read() if os.path.exists(history_file) else ""

prompt = f"""
तुम भारत के नंबर-1 वायरल Hindi Psychology YouTube Shorts क्रिएटर हो। 
तुम्हारा काम एक ऐसा चौंकाने वाला 'Human Psychology या Dark Psychology Fact' चुनना है जो इस लिस्ट में न हो: [{past_topics}].

नियम (Rules):
1. पहले 3 सेकंड (Hook): शुरुआत सीधे किसी चौंकाने वाली स्थिति या सवाल से करो ताकि देखने वाला स्क्रॉल न कर सके। कभी भी 'क्या आप जानते हैं' या 'नमस्कार दोस्तों' से शुरुआत मत करो।
2. भाषा और टोन: सरल, दमदार और रहस्यमयी हिंदी/हिंग्लिश का इस्तेमाल करो। वाक्य छोटे और तेज़ रखें।
3. लंबाई: स्क्रिप्ट ठीक 35 से 42 सेकंड (लगभग 85-100 शब्द) की होनी चाहिए।
4. अंत (Loop/CTA): आखिरी लाइन ऐसी हो जो व्यूअर को सोचने पर मजबूर करे या कमेंट करने के लिए उकसाए।
5. विज़ुअल कीवर्ड: Pixabay से डार्क, मूडी या ब्रेन से जुड़े वीडियो खोजने के लिए 2 शब्दों का सटीक English कीवर्ड दो।

सिर्फ़ नीचे दिए गए JSON फॉर्मेट में जवाब दो (कोई एक्स्ट्रा टेक्स्ट या मार्कडाउन नहीं):
{{
  "topic": "टॉपिक का 3-4 शब्दों का नाम",
  "title": "जिज्ञासा जगाने वाला हिंदी टाइटल (60 अक्षर से कम) #shorts #psychology #hindifacts",
  "description": "वीडियो का छोटा विवरण, 1 सवाल कमेंट के लिए, और 5 वायरल हैशटैग्स",
  "script": "सिर्फ़ बोलने वाली स्क्रिप्ट (बिना किसी ब्रैकेट, स्टार या इमोजी के)",
  "search_keyword": "dark mystery silhouette"
}}
"""

response = None
models_to_try = ["gemini-2.5-flash-lite", "gemini-3-flash-preview", "gemini-3.5-flash-lite", "gemini-2.0-flash"]
for m in models_to_try:
    try:
        print("Trying model:", m)
        response = client.models.generate_content(model=m, contents=prompt)
        if response and response.text:
            print("Success with model:", m)
            break
    except Exception as e:
        print(f"Model {m} failed:", e)
        time.sleep(3)

if not response or not response.text:
    raise RuntimeError("All Gemini models are currently busy.")

clean_json = response.text.replace("```json", "").replace("```", "").strip()
data = json.loads(clean_json)

with open(history_file, "a") as f:
    f.write(data["topic"] + ", ")

async def make_audio():
    communicate = edge_tts.Communicate(data["script"], "hi-IN-MadhurNeural", rate="+15%", pitch="-2Hz")
    await communicate.save("voice.mp3")

try:
    asyncio.run(make_audio())
    print("Audio created with Edge-TTS")
except Exception as e:
    print("Edge-TTS blocked, switching to Google TTS:", e)
    tts = gTTS(text=data["script"], lang="hi", slow=False)
    tts.save("voice.mp3")
    print("Audio created with gTTS")

audio = AudioFileClip("voice.mp3")
duration = audio.duration

pix_url = "https://" + "pixabay.com" + "/api/videos/"
res = requests.get(f"{pix_url}?key={PIXABAY_KEY}&q={data['search_keyword']}&per_page=5").json()

hits = res.get("hits", [])
if not hits:
    hits = requests.get(f"{pix_url}?key={PIXABAY_KEY}&q=dark+night&per_page=5").json().get("hits", [])

clips = []
total_vid_len = 0
for i, hit in enumerate(hits):
    if total_vid_len >= duration:
        break
    vid_url = hit["videos"]["medium"]["url"]
    vid_data = requests.get(vid_url).content
    fname = f"clip_{i}.mp4"
    with open(fname, "wb") as f:
        f.write(vid_data)
    clip = VideoFileClip(fname).resize(height=1920)
    if clip.w > 1080:
        clip = clip.crop(x_center=clip.w / 2, width=1080)
    else:
        clip = clip.resize(width=1080)
    clips.append(clip)
    total_vid_len += clip.duration

final_video = concatenate_videoclips(clips, method="compose")
if final_video.duration > duration:
    final_video = final_video.subclip(0, duration)
final_video = final_video.set_audio(audio)
final_video.write_videofile("final_short.mp4", fps=24, codec="libx264", audio_codec="aac")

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

media = MediaFileUpload("final_short.mp4", chunksize=-1, resumable=True)
request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
request.execute()
print("Success! Video Scheduled for:", publish_time)
# --- Instagram Reels Auto-Upload ---
import subprocess

ig_user_id = os.environ.get("IG_USER_ID", "").strip()
ig_token = os.environ.get("IG_ACCESS_TOKEN", "").strip()

if ig_user_id and ig_token:
    try:
        print("Uploading video to GitHub temporary branch for Instagram...")
        subprocess.run(["git", "config", "--local", "user.email", "action@github.com"], check=True)
        subprocess.run(["git", "config", "--local", "user.name", "GitHub Action"], check=True)
        subprocess.run(["git", "add", "-f", "final_short.mp4"], check=True)
        subprocess.run(["git", "commit", "-m", "Temp video for IG"], check=True)
        subprocess.run(["git", "push"], check=True)

        repo_name = os.environ.get("GITHUB_REPOSITORY", "anupkumarsinghrajput9-coder/MindCrafted-")
        raw_host = "".join(["https://", "raw.", "github", "usercontent.com", "/"])
        video_public_url = f"{raw_host}{repo_name}/main/final_short.mp4"
        print("Public Video URL:", video_public_url)
        time.sleep(5)

        graph_base = "".join(["https://", "graph.face", "book.com", "/v21.0/", ig_user_id])
        caption_text = f"{data['title']}\n\n{data['description']}"
        create_res = requests.post(
            f"{graph_base}/media",
            data={
                "media_type": "REELS",
                "video_url": video_public_url,
                "caption": caption_text,
                "share_to_feed": "true",
                "access_token": ig_token
            }
        ).json()
        print("IG Container:", create_res)

        container_id = create_res.get("id")
        if container_id:
            for _ in range(18):
                time.sleep(10)
                status_res = requests.get(
                    "".join(["https://", "graph.face", "book.com", "/v21.0/", container_id]),
                    params={"fields": "status_code", "access_token": ig_token}
                ).json()
                print("IG Status:", status_res)
                if status_res.get("status_code") == "FINISHED":
                    break
            pub_res = requests.post(
                f"{graph_base}/media_publish",
                data={"creation_id": container_id, "access_token": ig_token}
            ).json()
            print("Success! Instagram Reel Published:", pub_res)        # --- Facebook Page Auto-Post (Reels/Video) ---
        pages_url = "".join(["https://", "graph.face", "book.com", "/v21.0/", "me/accounts"])
        pages_res = requests.get(pages_url, params={"access_token": ig_token}).json()
        for pg in pages_res.get("data", []):
            if "mindcrafted" in pg.get("name", "").lower():
                pg_id = pg["id"]
                pg_token = pg["access_token"]
                fb_vid_url = "".join(["https://", "graph.face", "book.com", "/v21.0/", pg_id, "/videos"])
                fb_res = requests.post(
                    fb_vid_url,
                    data={
                        "file_url": video_public_url,
                        "description": caption_text,
                        "access_token": pg_token
                    }
                ).json()
                print("Success! Facebook Page Video Published:", fb_res)
                break


        subprocess.run(["git", "rm", "-f", "final_short.mp4"], check=True)
        subprocess.run(["git", "commit", "-m", "Clean temp video"], check=True)
        subprocess.run(["git", "push"], check=True)
    except Exception as ig_err:
        print("Instagram Upload Error:", ig_err)

