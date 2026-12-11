import os, glob, json
import pandas as pd
import numpy as np

csv_files = glob.glob('**/*.csv', recursive=True)
target_files = []
for f in csv_files:
    try:
        cols = pd.read_csv(f, nrows=1).columns.tolist()
        if 'leakage_group_id' in cols and 'paraphrase_group_id' in cols:
            target_files.append(f)
    except Exception:
        pass

print('?? ??????? ???????? ?????:', target_files)

class UnionFind:
    def __init__(self):
        self.parent = {}
    def find(self, x):
        if x not in self.parent:
            self.parent[x] = x
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x
    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra

summary_report = []

for fpath in target_files:
    df = pd.read_csv(fpath, encoding='utf-8-sig')
    before_leaks = 0
    valid_p = df.dropna(subset=['paraphrase_group_id'])
    for pid, grp in valid_p.groupby('paraphrase_group_id'):
        if grp['leakage_group_id'].nunique() > 1:
            before_leaks += 1

    uf = UnionFind()
    for _, row in df.iterrows():
        lg = f"L:{row['leakage_group_id']}"
        uf.find(lg)
        if pd.notna(row['paraphrase_group_id']) and str(row['paraphrase_group_id']).strip() != '':
            pg = f"P:{row['paraphrase_group_id']}"
            uf.union(lg, pg)

    df['unified_leakage_group_id'] = [uf.find(f"L:{x}") for x in df['leakage_group_id']]

    if 'split' in df.columns:
        unique_groups = sorted(df['unified_leakage_group_id'].unique())
        rng = np.random.RandomState(42)
        rng.shuffle(unique_groups)
        n = len(unique_groups)
        n_train, n_val = int(0.8 * n), int(0.1 * n)
        group_to_split = {}
        for idx, g in enumerate(unique_groups):
            if idx < n_train:
                group_to_split[g] = 'train'
            elif idx < n_train + n_val:
                group_to_split[g] = 'val'
            else:
                group_to_split[g] = 'test'
        df['split'] = df['unified_leakage_group_id'].map(group_to_split)

        after_para_leaks = sum(1 for _, g in df.dropna(subset=['paraphrase_group_id']).groupby('paraphrase_group_id') if g['split'].nunique() > 1)
        after_leak_leaks = sum(1 for _, g in df.groupby('unified_leakage_group_id') if g['split'].nunique() > 1)
        assert after_para_leaks == 0 and after_leak_leaks == 0, '? ?? ???? ???? ?????!'
    else:
        after_para_leaks, after_leak_leaks = 0, 0

    df.to_csv(fpath, index=False, encoding='utf-8-sig')
    info = {
        'file': fpath,
        'rows': len(df),
        'paraphrase_cross_group_leaks_before': before_leaks,
        'paraphrase_cross_split_leaks_after': after_para_leaks,
        'unified_group_cross_split_leaks_after': after_leak_leaks,
        'status': 'PASS_ZERO_LEAKAGE'
    }
    summary_report.append(info)
    print(json.dumps(info, ensure_ascii=False, indent=2))

os.makedirs('Dialect_Analysis', exist_ok=True)
with open('Dialect_Analysis/leakage_fix_qa_report.json', 'w', encoding='utf-8') as out:
    json.dump(summary_report, out, ensure_ascii=False, indent=2)
print('\n? ?? ??? ????? ????? ??????? ??: Dialect_Analysis/leakage_fix_qa_report.json')
