import sys, io, ast, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="backslashreplace")
import pandas as pd, openpyxl

ROOT = r"D:\Dialect_Datasets"

print("="*70, "\nALEXANDRIA conversation column structure\n", "="*70)
df = pd.read_parquet(fr"{ROOT}\Alexandria_Jordan\train-00000-of-00001.parquet")
print("all columns:", list(df.columns))
row = df.iloc[0]
dia = row["dialectal_conversation"]
print("type of dialectal_conversation:", type(dia).__name__)
# try to parse
import numpy as np
def parse_conv(x):
    if isinstance(x,(list,tuple)): return list(x)
    if hasattr(x,"tolist"): 
        try: return list(x)
        except: pass
    if isinstance(x,str):
        try: return ast.literal_eval(x)
        except Exception as e: return f"PARSE_ERR {e}"
    return x
p = parse_conv(dia)
print("parsed type:", type(p).__name__, "| len:", len(p) if hasattr(p,'__len__') else '?')
if isinstance(p,list) and p:
    print("first turn keys:", list(p[0].keys()) if isinstance(p[0],dict) else type(p[0]))
    print("first turn:", {k:str(v)[:50] for k,v in p[0].items()} if isinstance(p[0],dict) else p[0])
# english parallel
pe = parse_conv(row["english_conversation"])
print("english first turn text:", (pe[0].get('text','')[:60]) if isinstance(pe,list) and pe and isinstance(pe[0],dict) else pe)
print("other cols sample:", {c:str(row[c])[:40] for c in df.columns if c not in ('english_conversation','dialectal_conversation')})

print("\n", "="*70, "\nJODA xlsx columns + sample\n", "="*70)
jt = pd.read_excel(fr"{ROOT}\JODA\Dataset\diacritized_valid_set.xlsx", engine="openpyxl")
print("columns:", list(jt.columns))
print("shape:", jt.shape)
print("dtypes:", dict(jt.dtypes.astype(str)))
print("head rows:")
for i in range(min(3,len(jt))):
    print("  ", {c:str(jt.iloc[i][c])[:45] for c in jt.columns})
