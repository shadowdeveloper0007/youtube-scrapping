import os, json, argparse, google.oauth2.credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]

def authenticate():
    flow = InstalledAppFlow.from_client_secrets_file(CLIENT_SECRETS, SCOPES)
    creds = flow.run_local_server(port=0)
    return build("youtube", "v3", credentials=creds)

def upload(service, file: str, meta: dict):
    body = {
        "snippet": {
            "title": meta["title"],
            "description": meta["description"],
            "tags": meta.get("keywords", []),
            "categoryId": "10",  # Music – change if needed
        },
        "status": {"privacyStatus": "private"},  # change to "public" when ready
    }
    media = MediaFileUpload(file, chunksize=-1, resumable=True)
    req = service.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        _, response = req.next_chunk()
    print(f"[upload] {meta['title']} → https://youtu.be/{response['id']}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("video_file")
    parser.add_argument("meta_json")  # produced by fetch.py
    args = parser.parse_args()
    service = authenticate()
    meta = json.load(open(args.meta_json))
    upload(service, args.video_file, meta)