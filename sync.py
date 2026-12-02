import json, pathlib, subprocess, os, datetime, email.utils, xml.etree.ElementTree as E
from urllib.parse import quote
P=pathlib.Path("public")
P.mkdir(exist_ok=True)
A=P/"audio"
A.mkdir(exist_ok=True)
BASE="https://digiacomotj.github.io/Podcast-extractor/"
CHANNEL="https://www.youtube.com/@The4thDowns"
def yt(*args):
    return subprocess.check_output(["yt-dlp", "--no-warnings", *args], text=True)
db=P/"episodes.json"
episodes=json.loads(db.read_text()) if db.exists() else {}
listing=json.loads(yt("--flat-playlist","--dump-single-json","--playlist-end","30",CHANNEL+"/videos"))
for v in reversed(listing["entries"]):
    id=v["id"]
    if id in episodes: continue
    info=json.loads(yt("--no-playlist","--skip-download","--dump-single-json","https://www.youtube.com/watch?v="+id))
    subprocess.run(["yt-dlp","--no-playlist","-x","--audio-format","mp3","--postprocessor-args","ExtractAudio:-ac 1 -b:a 64k","-o",str(A/(id+".%(ext)s")),"https://www.youtube.com/watch?v="+id],check=True)
    f=A/(id+".mp3")
    if not f.is_file() or not f.stat().st_size: raise RuntimeError("Missing audio")
    episodes[id]={"title":info["title"],"description":info.get("description",""),"date":info["upload_date"],"duration":info.get("duration",0),"size":f.stat().st_size}
if not episodes: raise RuntimeError("No episodes found")
if sum(f.stat().st_size for f in A.glob("*.mp3"))>850_000_000: raise RuntimeError("Storage safety limit reached; migrate audio hosting")
ns="http://www.itunes.com/dtds/podcast-1.0.dtd"
E.register_namespace("itunes",ns)
root=E.Element("rss",version="2.0")
c=E.SubElement(root,"channel")
def add(p,k,v): E.SubElement(p,k).text=str(v)
add(c,"title","The 4th Downs")
add(c,"link",CHANNEL)
add(c,"description","Daily football podcast The 4th Downs.")
add(c,"language","en-us")
add(c,"{"+ns+"}author","The 4th Downs")
for id,v in sorted(episodes.items(),key=lambda x:x[1]["date"],reverse=True):
    i=E.SubElement(c,"item")
    add(i,"title",v["title"])
    add(i,"description",v["description"] or v["title"])
    add(i,"link","https://www.youtube.com/watch?v="+id)
    E.SubElement(i,"guid",isPermaLink="false").text=id
    add(i,"pubDate",email.utils.format_datetime(datetime.datetime.strptime(v["date"],"%Y%m%d").replace(tzinfo=datetime.timezone.utc)))
    add(i,"{"+ns+"}duration",v["duration"])
    E.SubElement(i,"enclosure",url=BASE+"audio/"+quote(id)+".mp3",length=str(v["size"]),type="audio/mpeg")
E.ElementTree(root).write(P/"feed.xml",encoding="utf-8",xml_declaration=True)
db.write_text(json.dumps(episodes,indent=2))
print("Episodes:",[v["title"] for v in episodes.values()])
