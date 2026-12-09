import sys, io, time, traceback
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="backslashreplace")
sys.path.insert(0, r"D:\Dialect_Analysis")
t0=time.time()
try:
    import dialect_eda as de
    stats = de.save_all()
    print("OK save_all in %.1fs" % (time.time()-t0))
    inv = stats["inventory"]
    print("datasets rows:", {r['dataset']+'/'+str(r['split']):r['records'] for r in inv})
    print("vocab:", stats["eda"]["vocab"])
    print("jo_ps_jaccard:", stats["eda"]["jo_ps_jaccard"])
    print("code_switch_pct:", stats["eda"]["code_switch_pct"])
    import os
    figs=sorted(os.listdir(r"D:\Dialect_Analysis\visualizations"))
    print("figures (%d):"%len(figs), figs)
except Exception:
    print("ERROR\n"+traceback.format_exc())
