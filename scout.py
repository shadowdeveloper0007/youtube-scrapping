import os, json, re, requests

def search_yt(query: str, max_res: int = 20):
    """Returns list of dicts with url, title, view_count, description."""
    url = "https://www.youtube.com/youtubei/v1/search"
    payload = {
        "query": query,
        "context": {"client": {"clientName": "WEB", "clientVersion": "2.20231127.01.00"}},
    }
    headers = {"User-Agent": "Mozilla/5.0"}
    items = []
    continuation = None

    while len(items) < max_res:
        if continuation:
            payload["continuation"] = continuation
        r = requests.post(url, json=payload, headers=headers, timeout=15)
        r.raise_for_status()
        data = r.json()

        # first call
        if "contents" in data:
            tab = data["contents"]["twoColumnSearchResultsRenderer"]["primaryContents"]["sectionListRenderer"]["contents"][0]["itemSectionRenderer"]["contents"]
        else:  # continuation
            tab = data["onResponseReceivedCommands"][0]["appendContinuationItemsAction"]["continuationItems"]

        for video in tab:
            if "videoRenderer" not in video:
                continue
            v = video["videoRenderer"]
            items.append({
                "url": f"https://www.youtube.com/watch?v={v['videoId']}",
                "title": v["title"]["runs"][0]["text"],
                "view_count": int(v["viewCountText"]["simpleText"].replace(",", "").split()[0]),
                "description": v.get("descriptionSnippet", {}).get("runs", [{}])[0].get("text", ""),
            })
            if len(items) >= max_res:
                break

        # grab continuation token for next page
        continuation = None
        for item in tab:
            if "continuationItemRenderer" in item:
                continuation = item["continuationItemRenderer"]["continuationEndpoint"]["continuationCommand"]["token"]
                break
        if not continuation:
            break

    # Return raw search items; filtering (min view count, watermark keywords)
    # is handled by the caller (app.py) so this module has no external
    # configuration dependency.
    return items

if __name__ == "__main__":
    # Simple CLI usage: set QUERY via environment or edit below
    QUERY = os.environ.get('SCOUT_QUERY', 'time travel ancient history')
    OUT = os.environ.get('SCOUT_OUTPUT', './downloaded')
    os.makedirs(OUT, exist_ok=True)
    candidates = search_yt(QUERY)
    json.dump(candidates, open(f"{OUT}/candidates.json", "w", encoding="utf8"), indent=2, ensure_ascii=False)
    print(f"[scout] {len(candidates)} videos discovered → saved to {OUT}/candidates.json")