import os, json, yt_dlp
from mutagen.mp4 import MP4

# Defaults for the standalone fetch script; kept here so this module can run
# even if `config.py` was removed. Adjust via environment vars if needed.
OUTPUT_DIR = os.environ.get('FETCH_OUTPUT_DIR', './downloaded')
PREFERRED_RES = os.environ.get('FETCH_PREFERRED_RES', 'best[height<=1080]')

def set_meta(path: str, meta: dict):
    video = MP4(path)
    video["\xa9nam"] = meta["title"]
    video["\xa9day"] = meta["publish_date"]
    video["\xa9cmt"] = meta["description"]
    video["\xa9gen"] = ",".join(meta.get("keywords", []))
    video.save()

def download(candidate: dict):
    url = candidate["url"]
    outtmpl = f"{OUTPUT_DIR}/%(id)s.%(ext)s"
    ydl_opts = {
        "outtmpl": outtmpl,
        "format": PREFERRED_RES,
        "writeinfojson": True,               # keeps full metadata json
        "noplaylist": True,
        "quiet": True,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        filename = ydl.prepare_filename(info).replace(".webm", ".mp4").replace(".mkv", ".mp4")
        set_meta(filename, {"title": info["title"],
                            "publish_date": info.get("upload_date", ""),
                            "description": info.get("description", ""),
                            "keywords": info.get("tags", [])})
        return filename

if __name__ == "__main__":
    candidates = json.load(open(f"{OUTPUT_DIR}/candidates.json"))
    for c in candidates:
        try:
            f = download(c)
            print(f"[fetch] saved → {f}")
        except Exception as e:
            print(f"[fetch] skip {c['url']} – {e}")