# -*- coding: utf-8 -*-
"""Phase 4.1 — verify every independent-audit claim against the ACTUAL pilot files.
Memory-lean, stdlib only. Reports, modifies nothing."""
import os, csv, json, collections, unicodedata, re

PILOT = r"D:\Dialect_Analysis\Phase4\02_pilot_annotation"
JSONL = os.path.join(PILOT, "Urban_Pilot_Dataset.jsonl")
BIO = os.path.join(PILOT, "Urban_NER_BIO.jsonl")

def load(path):
    return [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]

rows = load(JSONL)
bio = {r["record_id"]: r for r in load(BIO)}

print("="*70); print("CLAIM 1 — duplication / leakage"); print("="*70)
qs = [r["user_query"] for r in rows]
uniq = set(qs)
print(f"records={len(rows)}  unique_user_query={len(uniq)}  repeats={len(rows)-len(uniq)}")
dup = {q:c for q,c in collections.Counter(qs).items() if c>1}
print(f"distinct repeated strings={len(dup)}  extra_records={sum(c-1 for c in dup.values())}")
# identical query across different paraphrase groups
q2pg = collections.defaultdict(set)
for r in rows:
    q2pg[r["user_query"]].add(r["paraphrase_group_id"])
split_q = {q:sorted(p) for q,p in q2pg.items() if len(p)>1}
print(f"identical queries assigned to >1 paraphrase group={len(split_q)}")
for q,p in list(split_q.items())[:5]:
    print("   ", repr(q[:40]), "->", p)
# per-intent: records, distinct queries, distinct paraphrase groups
print("\nper-intent  records / distinct-queries / distinct-PGs:")
byintent = collections.defaultdict(list)
for r in rows: byintent[r["intent_primary"]].append(r)
for it in sorted(byintent):
    rs=byintent[it]; dq=len({r["user_query"] for r in rs}); dpg=len({r["paraphrase_group_id"] for r in rs})
    flag = "  <-- LOW" if dq<3 or dpg<2 else ""
    print(f"   {it:30s} {len(rs):3d} / {dq:3d} / {dpg:3d}{flag}")

print("\n"+"="*70); print("CLAIM 2 — BIO vs char-offset reconstruction"); print("="*70)
# reconstruct entity spans from BIO + token_spans, compare to character_offsets
def recon(b):
    toks, tags, sp = b["tokens"], b["bio_tags"], b["token_spans"]
    out=[]; i=0
    while i<len(tags):
        t=tags[i]
        if t.startswith("B-"):
            typ=t[2:]; a=sp[i][0]; e=sp[i][1]; j=i+1
            while j<len(tags) and tags[j]==f"I-{typ}": e=sp[j][1]; j+=1
            out.append((typ,a,e)); i=j
        else: i+=1
    return out
mismatch=[]
for r in rows:
    rid=r["record_id"]; b=bio[rid]; q=r["user_query"]
    rec=recon(b)
    stored=[(e.get("ner_label"), e["start"], e["end"]) for e in r.get("character_offsets",[])]
    # compare as sets of (type,start,end)
    if sorted(rec)!=sorted((t,a,e) for t,a,e in stored):
        mismatch.append((rid, rec, stored, q))
print(f"records where BIO-reconstructed spans != stored char_offsets: {len(mismatch)}")
for rid,rec,st,q in mismatch[:8]:
    print(f"   {rid}: recon={rec} stored={st}  q={q!r}")

print("\n"+"="*70); print("CLAIM 2b — diacritics split into own tokens"); print("="*70)
COMB = lambda ch: unicodedata.category(ch)=="Mn" or "\u064B"<=ch<="\u0652" or ch=="\u0670"
bad=[]
for r in rows:
    for tk in r["tokens"]:
        if tk and all(COMB(c) for c in tk):
            bad.append((r["record_id"], tk)); break
print(f"records with a token that is ONLY combining marks: {len(bad)}")
for rid,tk in bad[:8]: print(f"   {rid}: lone-mark token U+{ord(tk[0]):04X}")
# also: any query that CONTAINS tashkeel at all
with_tash=[r["record_id"] for r in rows if any("\u064B"<=c<="\u0652" or c=="\u0670" for c in r["user_query"])]
print(f"records whose user_query contains tashkeel: {len(with_tash)} -> {with_tash[:10]}")

print("\n"+"="*70); print("CLAIM 3 — entity coverage"); print("="*70)
tc=collections.Counter()
for r in rows:
    for e in r.get("character_offsets",[]): tc[e.get("ner_label")]+=1
schema=json.load(open(os.path.join(r"D:\Dialect_Analysis\Phase4\02_pilot_annotation","Entity_Label_Map.json"),encoding="utf-8"))
for t in schema["ner_types"]:
    print(f"   {t:26s} {tc.get(t,0)}")
print("absent:", [t for t in schema["ner_types"] if tc.get(t,0)==0])

print("\n"+"="*70); print("CLAIM 4 — specific records"); print("="*70)
for rid in ["URB-0027","URB-0028","URB-0029","URB-0272","URB-0296"]:
    r=next((x for x in rows if x["record_id"]==rid),None)
    if r:
        print(f"\n{rid}: q={r['user_query']!r}")
        print(f"   intent={r['intent_primary']} tool={r['expected_tool']} args={r['expected_tool_arguments']} cap={r['capability_status']}")
        print(f"   tokens={r['tokens']}")
        print(f"   bio={r['bio_tags']}")
        print(f"   char_off={r.get('character_offsets')}")
