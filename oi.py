# Usage: python3 oi.py --usdinr 93.6496 --fxdate 2026-12-30 --end 2026-12-30 --page oi.html --cues cues.json
# Works out every F&O stock from NSE's public daily files and swaps the data block inside the page, nothing else.
# cues.json: {"note":"one line or empty","cues":[{"s":"NSE symbol","t":"cue text","src":[["Label","https://..."]]}]}
import argparse,csv,datetime as dt,io,json,os,re,subprocess,sys,time,zipfile
a=argparse.ArgumentParser(); a.add_argument("--usdinr",type=float,required=True); a.add_argument("--fxdate",required=True); a.add_argument("--end",required=True); a.add_argument("--page",required=True); a.add_argument("--cues",required=True); a=a.parse_args()
end=dt.date.fromisoformat(a.end); fxd=dt.date.fromisoformat(a.fxdate); day1=dt.timedelta(1); os.makedirs("cache",exist_ok=True)
B="https://nsearchives.nseindia.com/"
def get(url,name):
    p="cache/"+name
    if os.path.exists(p): return p
    c=subprocess.run(["curl","-s","-m","60","-o",p,"-w","%{http_code}","-A","Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36","-H","Referer: https://www.nseindia.com/",B+url],capture_output=True,text=True).stdout.strip()
    if c=="200": return p
    if os.path.exists(p): os.remove(p)
    if c=="404": return None
    sys.exit(f"STOP: NSE answered HTTP {c} for {name}")
def bhav(seg,d):
    p=get(f"content/{seg.lower()}/BhavCopy_NSE_{seg}_0_0_0_{d:%Y%m%d}_F_0000.csv.zip",f"{seg}{d:%Y%m%d}.zip")
    if not p: return None
    z=zipfile.ZipFile(p); return list(csv.DictReader(io.TextIOWrapper(z.open(z.namelist()[0]))))
def fo(d):
    R=bhav("FO",d); o={}
    if not R: return None
    for r in R:
        if r["FinInstrmTp"]!="STF": continue
        s=o.setdefault(r["TckrSymb"],{"chg":0,"ser":{},"lots":{}}); x=r["XpryDt"]
        s["ser"][x]=int(float(r["OpnIntrst"])); s["chg"]+=int(float(r["ChngInOpnIntrst"])); s["px"]=float(r["UndrlygPric"]); s["lots"][x]=r["NewBrdLotQty"]
    return o
def cash(d):
    p=get(f"products/content/sec_bhavdata_full_{d:%d%m%Y}.csv",f"cash{d:%Y%m%d}.csv"); o={}
    if not p: return None
    for r in csv.DictReader(open(p,newline="")):
        r={k.strip():(v or "").strip() for k,v in r.items() if k}
        if r["SERIES"]!="EQ" or r["DELIV_QTY"] in("","-"): continue
        if dt.datetime.strptime(r["DATE1"],"%d-%b-%Y").date()!=d: os.remove(p); return None
        o[r["SYMBOL"]]=(float(r["TTL_TRD_QNTY"]),float(r["DELIV_QTY"]),float(r["PREV_CLOSE"]),float(r["CLOSE_PRICE"]),float(r["OPEN_PRICE"]))
    return o
C=fo(end)
if not C: sys.exit(f"STOP: no F&O file for {end}")
D=[]; d=end
while len(D)<21:
    if (end-d).days>50: sys.exit("STOP: too few cash files")
    c=cash(d) if d.weekday()<5 or d==end else None
    if c: D.append((d,c))
    elif d==end: sys.exit(f"STOP: no cash delivery file for {end}")
    elif d.weekday()<5: print("# no cash file, taken as holiday:",d)
    d-=day1
P=fo(D[1][0])
if not P: sys.exit(f"STOP: no F&O file for {D[1][0]}")
M={}
def fo2(d):
    if d not in M: M[d]=fo(d) or {}
    return M[d]
def act(s,i):
    """share multiple if s went ex split/bonus on session i: same-expiry lot size must change AND the open must gap to match"""
    n=D[i][1].get(s)
    if not n or i+1>=len(D) or .9<n[4]/n[2]<1.1: return 1.0
    x,y=fo2(D[i][0]).get(s),fo2(D[i+1][0]).get(s)
    if not x or not y: return 1.0
    for k in x["lots"]:
        if k in y["lots"]:
            F=float(x["lots"][k])/float(y["lots"][k])
            if F!=1 and .75<n[4]*F/n[2]<1.33: return F
    print(f"# {s}: big open gap on {D[i][0]}, no lot change, treated as a real move"); return 1.0
def mult(s):
    f=1.0; v=[]; w=[]
    for i,(d,c) in enumerate(D):
        if s not in c: return None
        if i:
            F=act(s,i-1)
            if F!=1: f*=F; print(f"# {s}: split or bonus on {D[i-1][0]}, older volumes scaled x{F:g}")
            v.append(c[s][0]*f); w.append(c[s][1]*f)
    t=D[0][1][s]; return t[0]/(sum(v)/20),t[1]/(sum(w)/20)
old=open(a.page,encoding="utf-8").read(); m0=re.search(r"const DATA=(\{.*?\});\nconst END=",old,re.S)
if not m0: sys.exit("STOP: data block not found in the page")
O=json.loads(m0[1]); TK=O.get("tk",{}); SEC=O.get("sec",{})
R=[]; notes=[]
for s,c in C.items():
    p=P.get(s); n=D[0][1].get(s); tot=sum(c["ser"].values()); oi=tot*c["px"]/a.usdinr/1e6
    if not p: R.append([s,"New to F&O",(n[3]/n[2]-1)*100 if n else None,None,None,oi,c["px"]]); continue
    F=act(s,0); base=sum(v for k,v in p["ser"].items() if k in c["ser"])*F
    if F!=1: c["chg"]=tot-base; notes.append(f"{s}: split or bonus on the day, old OI and price adjusted.")
    if tot-base!=c["chg"] or not base: notes.append(f"{s}: OI does not tie out, left out."); continue
    if F==1 and any(c["lots"][k]!=p["lots"][k] for k in p["ser"] if k in c["ser"]): notes.append(f"{s}: lot size changed, check this row.")
    if F==1 and n and not .9<n[4]/n[2]<1.1: notes.append(f"{s}: opened {(n[4]/n[2]-1)*100:+.0f}% with no lot size change, treated as a real move.")
    o=c["chg"]/base*100; x=(c["px"]*F/p["px"]-1)*100; u=c["chg"]*c["px"]/a.usdinr/1e6
    b="No change" if not x or not o else ("Fresh long" if x>0 else "Fresh short") if o>0 else ("Short cover" if x>0 else "Long unwinding")
    R.append([s,b,x,o,u,oi,c["px"]])
rank={}
for q in("Fresh long","Fresh short","Long unwinding","Short cover"):
    v=[r for r in R if r[1]==q]
    rk=lambda i:{r[0]:n for n,r in enumerate(sorted(v,key=lambda r:-abs(r[i])),1)}
    rp,ro=rk(2),rk(3); v.sort(key=lambda r:(rp[r[0]]+ro[r[0]],-abs(r[4])))
    for n,r in enumerate(v,1): rank[r[0]]=n
isin={r["TckrSymb"]:r["ISIN"] for r in bhav("CM",end) or [] if r["SctySrs"]=="EQ"}
S=[r[0] for r in R if r[0] in isin and r[0] not in TK]
for i in range(0,len(S),10):
    b=S[i:i+10]; body=json.dumps([{"idType":"ID_ISIN","idValue":isin[s],"exchCode":"IN"} for s in b])
    for _ in range(5):
        try:
            j=json.loads(subprocess.run(["curl","-s","-m","30","-X","POST","https://api.openfigi.com/v3/mapping","-H","Content-Type: application/json","-d",body],capture_output=True,text=True).stdout)
            for s,x in zip(b,j):
                t={y["ticker"] for y in x.get("data",[]) if y["securityType2"]=="Common Stock" and "/" not in y["ticker"]}
                if len(t)==1: TK[s]=t.pop()+" IN"
            break
        except Exception: time.sleep(20)
no=[r[0] for r in R if r[0] not in TK]
if no: notes.append("No Bloomberg ticker found, NSE name shown: "+", ".join(no)+".")
if a.fxdate!=a.end: notes.append(f"USD/INR is from {a.fxdate}.")
near=lambda Z:min(k for v in Z.values() for k in v["ser"])
if near(C)==a.end: notes.append("Expiry day: some of the OI cuts are positions not rolled.")
elif near(P)!=near(C): notes.append("First day after expiry: the expired contracts are left out of the earlier OI.")
rows=[]; f2=lambda v,k:None if v is None else round(v,k)
for s,b,x,o,u,oi,px in R:
    m=mult(s); rows.append([s,b,rank.get(s),f2(x,4),f2(o,4),f2(u,4),f2(m and m[0],4),f2(m and m[1],4),f2(oi,1),px])
K=json.load(open(a.cues,encoding="utf-8")); have={r[0] for r in rows}
bad=[c["s"] for c in K["cues"] if c["s"] not in have or any(not l[1].startswith("https://") for l in c["src"])]
if bad: sys.exit(f"STOP: cue for a name that is not in the data, or a bad link: {bad}")
new={"close":a.end,"prev":str(D[1][0]),"fx":a.usdinr,"notes":notes,"note":K.get("note",""),"cues":K["cues"],"rows":rows,"tk":TK,"sec":SEC}
js="const DATA="+json.dumps(new,separators=(",",":"),ensure_ascii=False).replace("<","\\u003c")+";\nconst END="
open(a.page,"w",encoding="utf-8").write(old[:m0.start()]+js+old[m0.end():])
print("OK",a.end,"stocks",len(rows),"no sector:",[r[0] for r in rows if r[0] not in SEC])
for n in notes: print("#",n)
