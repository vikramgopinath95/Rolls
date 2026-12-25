import sys,re,json,csv,io,os,zipfile,subprocess,datetime as dt
# usage: python3 divs.py index.html TODAY(YYYY-MM-DD)   adds newly announced dividends to the page, from NSE daily files
P,T=sys.argv[1],dt.date.fromisoformat(sys.argv[2]); A=dt.date.fromisoformat; one=dt.timedelta(1)
def get(u,p):
    c=subprocess.run(["curl","-s","-m","60","-A","Mozilla/5.0","-H","Referer: https://www.nseindia.com/","-o",p,"-w","%{http_code}","https://nsearchives.nseindia.com/"+u],capture_output=True,text=True).stdout
    if c=="404": return None
    if c!="200" or not zipfile.is_zipfile(p): sys.exit(f"STOP: NSE answered {c} for {u}")
    return zipfile.ZipFile(p)
h=open(P,encoding="utf-8").read(); m=re.search(r"const DIVS=(\{.*?\});\n//ENDDIVS",h,re.S)
if not m: sys.exit("STOP: dividend block not found in the page")
D=json.loads(m[1]); R={(r[0],r[1]):r for r in D["rows"]}; new=[]; asof=A(D["asof"])
read=lambda z,k:next(csv.DictReader(io.StringIO(z.read(n).decode("latin1"))) for n in z.namelist() if re.match(k+r"\d",n.lower().split("/")[-1]))
def clean(r): return {(k or "").strip():(v or "").strip() for k,v in r.items() if isinstance(v,(str,type(None)))}
z=get(f"content/fo/BhavCopy_NSE_FO_0_0_0_{T:%Y%m%d}_F_0000.csv.zip","fo.zip")
if not z: sys.exit(f"STOP: no NSE futures file for {T}")
px,ex={},set()
for r in csv.DictReader(io.TextIOWrapper(z.open(z.namelist()[0]))):
    if r["FinInstrmTp"]=="STF": px[r["TckrSymb"]]=float(r["UndrlygPric"]); ex.add(r["XpryDt"])
fresh=sorted(set(px)-set(D["px"])); gone=sorted(set(D["px"])-set(px)); d=asof+one; got=0
while d<=T:
    z=get(f"archives/equities/bhavcopy/pr/PR{d:%d%m%y}.zip","pr.zip") if d.weekday()<5 or d==T else None
    if z:
        got+=1; close={r["SYMBOL"]:float(r["CLOSE_PRICE"]) for r in map(clean,read(z,"pd")) if r.get("SERIES") in("EQ","BE") and r.get("CLOSE_PRICE")}; seen={}; cut=set()
        for r in map(clean,read(z,"bc")):
            s,p=r["SYMBOL"],r["PURPOSE"].upper()
            if r["SERIES"] not in("EQ","BE") or s not in px or not r["EX_DT"]: continue
            e=r["EX_DT"]; e=dt.datetime.strptime(e,"%Y-%m-%d" if e[4]=="-" else "%d/%m/%Y").date(); n=[float(x) for x in re.findall(r"\d+(?:\.\d+)?",p)]
            k=n[0]/n[1]+1 if p.startswith("BONUS") else n[0]/n[1] if "SPLT" in p else None
            if k and e==d and (s,k) not in cut:
                cut.add((s,k))
                for q in R.values():
                    if q[0]==s and A(q[1])<=d: q[3]=round(q[3]/k,3)
            elif re.search("DIV|SPDV",p) and not k and n: seen.setdefault((s,e),{})[round(sum(n),3)]=p
        for key in [k for k in R if A(k[1])>=d and k not in {(a,str(b)) for a,b in seen} and A(k[1])>asof and (A(k[1])-d).days<=2]: new.append(("DROPPED",*key)); del R[key]
        for (s,e),v in seen.items():
            amt=round(sum(v),3); t=" ".join(v.values()); typ="Special" if re.search("SPL|SPDV|SP DIV|SPDIV",t) else "Interim" if "INT" in t else "Final"; o=R.get((s,str(e)))
            if o and o[2]==amt: continue
            R[(s,str(e))]=[s,str(e),amt,amt,round(amt/close[s]*100,3),typ]; new.append((s,str(e),amt))
    d+=one
if not got and asof<T: sys.exit(f"STOP: no NSE dividend file for {T}")
D.update(asof=str(T),exp=sorted(ex)[:3],px=px,rows=sorted(R.values()))
h=h[:m.start()]+"const DIVS="+json.dumps(D,separators=(",",":"))+";\n//ENDDIVS"+h[m.end():]
open(P,"w",encoding="utf-8").write(h); print("DIVIDENDS as of",T,"rows",len(R),"new",new,"new F&O names without history",fresh,"left F&O",gone)
