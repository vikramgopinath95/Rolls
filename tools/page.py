import sys,json,re,openpyxl
# usage: python3 page.py tracker_YYYYMMDD.xlsx index.html   (swaps the data block inside the page, nothing else)
wb=openpyxl.load_workbook(sys.argv[1]); D={}
for n in("Dashboard","Roll % by day","Roll cost by day"):
    o={}
    for i,r in enumerate(wb[n].iter_rows(values_only=True),1):
        c=[None if isinstance(x,str) and x.startswith("=") else round(x,6 if "%" in n else 3) if isinstance(x,float) else x for x in r]
        if any(x is not None for x in c): o[i]=c
    D[n]=o
h=open(sys.argv[2],encoding="utf-8").read(); new="const DATA="+json.dumps(D,separators=(",",":"),ensure_ascii=False).replace("</","<\\/")+";\nconst SRC="
h,k=re.subn(r"const DATA=\{.*?\};\nconst SRC=",lambda m:new,h,flags=re.S)
if k!=1: sys.exit("STOP: data block not found in the page")
open(sys.argv[2],"w",encoding="utf-8").write(h); print("PAGE",D["Dashboard"][1][0],"stocks",len(D["Dashboard"])-3)
