import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="backslashreplace")
import time
t0=time.time()
exec(open("setup_code.py",encoding="utf-8").read())

# counts
for c in ["Jordan","Palestine"]:
    for sp in ["train","dev","test"]:
        df=load_alexandria(c,sp)
        tt=alex_turns(df,c,sp)
        print(f"Alexandria {c:9} {sp:5}: {len(df):5} convs, {len(tt):6} turns")
print("JODA valid rows:", len(load_joda("valid")))
mk=load_maknuune(); print("Maknuune entries:", len(mk))

# arabic helpers sanity
s="عندك خيارات عُضوية لهالمشكلة؟ organic ya zalame 3anjad"
print("tokenize:", tokenize(s)[:8])
print("normalize:", normalize_ar(s)[:40])
print("arabic_ratio %.2f code_switch %s arabizi %s" % (arabic_ratio(s), is_code_switch(s), arabizi_tokens("ya zalame 3anjad")))

# arabic font render test -> save a tiny bar chart with arabic labels
import matplotlib.pyplot as plt
fig,axp=plt.subplots(figsize=(5,3))
labels=["الزراعة","الصحة","التعليم"]; vals=[3,5,2]
axp.bar([ar(x) for x in labels], vals, color="#2F6B4F")
axp.set_title(ar("اختبار عرض العربية"))
fig.tight_layout(); fig.savefig("_arabic_font_test.png", dpi=90); plt.close(fig)
print("saved _arabic_font_test.png | elapsed %.1fs" % (time.time()-t0))
