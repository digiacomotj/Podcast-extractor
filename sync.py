import datetime, email.utils, io, json, os, pathlib, re, subprocess, tempfile
import xml.etree.ElementTree as E
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload

BASE="https://digiacomotj.github.io/Podcast-extractor/"
CHANNEL="https://www.youtube.com/@The4thDowns"
ROOT="15aItKyEi5-Sn9iHh7tgDLgEJzNpsk9BK"
P=pathlib.Path("public")
A=P/"audio"
A.mkdir(parents=True,exist_ok=True)
secret=os.environ.get("DRIVE_SERVICE_ACCOUNT_JSON")
if not secret: raise SystemExit("Missing DRIVE_SERVICE_ACCOUNT_JSON repository secret")
creds=service_account.Credentials.from_service_account_info(json.loads(secret),scopes=["https://www.googleapis.com/auth/drive.readonly"])
drive=build("drive","v3",credentials=creds,cache_discovery=False)
def children(parent):
    token=None
    while True:
        r=drive.files().list(q=f"'{parent}' in parents and trashed=false",fields="nextPageToken,files(id,name,mimeType,size)",pageSize=100,pageToken=token).execute()
        yield from r["files"]
        token=r.get("nextPageToken")
        if not token: break
def download(file_id, dest):
    with open(dest,"wb") as f:
        d=MediaIoBaseDownload(f,drive.files().get_media(fileId=file_id))
        done=False
        while not done: _,done=d.next_chunk()
def folders(parent):
    return [x for x in children(parent) if x["mimeType"]=="application/vnd.google-apps.folder"]
seed=json.loads(pathlib.Path("episode-metadata.json").read_text())
db=P/"episodes.json"
episodes=json.loads(db.read_text()) if db.exists() else {}
for year in folders(ROOT):
    if not re.fullmatch(r"\d{4}",year["name"]): continue
    for month in folders(year["id"]):
        for day in folders(month["id"]):
            date=day["name"]
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}",date): continue
            files=list(children(day["id"]))
            videos=[f for f in files if f["name"].lower().endswith(".mp4")]
            if not videos: continue
            with tempfile.TemporaryDirectory() as tmp:
                tmp=pathlib.Path(tmp)
                meta=seed.get(date)
                if not meta:
                    manifests=[f for f in files if f["name"]=="episode.json"]
                    if len(manifests)!=1:
                        print("Waiting for episode.json:",date); continue
                    download(manifests[0]["id"],tmp/"episode.json")
                    meta=json.loads((tmp/"episode.json").read_text())
                vid=meta["youtube_id"]
                if not re.fullmatch(r"[A-Za-z0-9_-]{11}",vid): raise ValueError("Invalid video ID")
                if not meta["title"] or not meta["description"]: raise ValueError("Missing metadata")
                matches=[f for f in videos if f["name"]==meta["filename"]]
                if len(matches)!=1: raise ValueError("Missing or ambiguous master: "+date)
                out=A/(vid+".mp3")
                if vid not in episodes or not out.exists():
                    src=tmp/"master.mp4"
                    download(matches[0]["id"],src)
                    if src.stat().st_size!=int(matches[0]["size"]): raise ValueError("Incomplete download")
                    subprocess.run(["ffmpeg","-v","error","-y","-i",str(src),"-map","0:a:0","-ac","1","-b:a","64k",str(out)],check=True)
                duration=round(float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","default=nw=1:nk=1",str(out)],text=True)))
                if duration<=0: raise ValueError("Empty audio")
                if meta.get("duration") and abs(duration-meta["duration"])>3: raise ValueError("Duration mismatch: "+date)
                subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(out),"-f","null","-"],check=True)
                episodes[vid]={"title":meta["title"],"description":meta["description"],"date":date,"duration":duration,"size":out.stat().st_size}
if not episodes: raise RuntimeError("No episodes")
total=sum(f.stat().st_size for f in A.glob("*.mp3"))
if total>850_000_000: raise RuntimeError("Storage safety limit reached")
ns="http://www.itunes.com/dtds/podcast-1.0.dtd"
atom="http://www.w3.org/2005/Atom"
E.register_namespace("itunes",ns)
E.register_namespace("atom",atom)
root=E.Element("rss",version="2.0")
c=E.SubElement(root,"channel")
def add(p,k,v): E.SubElement(p,k).text=str(v)
def it(k): return "{"+ns+"}"+k
add(c,"title","The 4th Downs")
add(c,"link",CHANNEL)
add(c,"description","Daily sports podcast The 4th Downs.")
add(c,"language","en-us")
add(c,it("author"),"The 4th Downs")
add(c,it("explicit"),"true")
E.SubElement(E.SubElement(c,it("category"),text="Sports"),it("category"),text="Football")
E.SubElement(c,"{"+atom+"}link",href=BASE+"feed.xml",rel="self",type="application/rss+xml")
for vid,v in sorted(episodes.items(),key=lambda x:x[1]["date"],reverse=True):
    i=E.SubElement(c,"item")
    add(i,"title",v["title"])
    add(i,"description",v["description"])
    add(i,"link","https://www.youtube.com/watch?v="+vid)
    E.SubElement(i,"guid",isPermaLink="false").text=vid
    add(i,"pubDate",email.utils.format_datetime(datetime.datetime.fromisoformat(v["date"]+"T12:00:00+00:00")))
    add(i,it("duration"),v["duration"])
    add(i,it("explicit"),"true")
    E.SubElement(i,"enclosure",url=BASE+"audio/"+vid+".mp3",length=str(v["size"]),type="audio/mpeg")
E.ElementTree(root).write(P/"feed.xml",encoding="utf-8",xml_declaration=True)
assert len(E.parse(P/"feed.xml").findall("./channel/item"))==len(episodes)
db.write_text(json.dumps(episodes,indent=2,ensure_ascii=False))
print(json.dumps(episodes,indent=2,ensure_ascii=False))
print("Audio bytes:",total)
