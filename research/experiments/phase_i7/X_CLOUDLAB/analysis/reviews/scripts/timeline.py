"""Measured timeline figure (DESCRIPTIVE) from two traced trials of the same entry-round."""
import sys, json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

trials_dir, out_png, entry, rnd, span_us = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], float(sys.argv[5])
INK, MUTED, GRID = '#1f2328', '#6e7781', '#d0d7de'
C_COMMIT, C_FLUSH, C_READ, C_WAIT = '#3b5bdb', '#e8590c', '#2b8a3e', '#adb5bd'
fig, axes = plt.subplots(2, 1, figsize=(11, 6.2), sharex=True)
for ax, arm in zip(axes, ('A', 'AMIN')):
    tid = f'{entry}_traced_{rnd}_{arm}'
    art = json.load(open(f'{trials_dir}/{tid}_a1.json'))
    df = pd.read_csv(f'{trials_dir}/{art["result"]["phase_trace"]["file"]}')
    t0 = df.lock_acquired.dropna().median()  # middle of the window
    t0 = df[(df.op == 'w') & (df.lock_acquired >= t0)].lock_acquired.min()  # align on a commit acquisition
    t1 = t0 + span_us * 1e3
    readers = sorted(df[df.op == 'r'].worker.unique())
    rows = {('w', 0): 0}
    for i, r in enumerate(readers):
        rows[('r', r)] = i + 1
    def bar(y, a, b, color, h=0.6, alpha=1.0):
        a, b = max(a, t0), min(b, t1)
        if b > a:
            ax.broken_barh([((a - t0) / 1e3, (b - a) / 1e3)], (y - h / 2, h), facecolors=color, alpha=alpha, lw=0)
    w = df[(df.op == 'w') & (df.lock_released >= t0) & (df.lock_acquired <= t1)]
    for _, x in df[(df.op == 'w') & (df.flush_released >= t0) & (df.lock_acquired <= t1)].iterrows():
        bar(0, x.lock_acquired, x.lock_released, C_COMMIT)
        if not np.isnan(x.flush_acquired):
            bar(0, x.flush_acquired, x.flush_released, C_FLUSH)
    for _, x in df[(df.op == 'r') & (df.lock_released >= t0) & (df.lock_enter <= t1)].iterrows():
        y = rows[('r', x.worker)]
        bar(y, x.lock_enter, x.lock_acquired, C_WAIT, h=0.25)
        bar(y, x.lock_acquired, x.lock_released, C_READ)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels(['writer'] + [f'reader {r}' for r in readers], color=INK, fontsize=8)
    ax.invert_yaxis()
    ax.set_title(f'{tid}  ({"CoarseLock" if arm == "A" else "Lease"})', loc='left', fontsize=10, color=INK)
    ax.grid(axis='x', color=GRID, lw=0.6); ax.set_axisbelow(True)
    for s in ('top', 'right'):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=MUTED)
axes[-1].set_xlabel('time since a commit lock acquisition near mid-window (us)', color=INK)
from matplotlib.patches import Patch
fig.legend(handles=[Patch(color=C_COMMIT, label='commit lock hold'), Patch(color=C_FLUSH, label='flush-check lock hold'),
                    Patch(color=C_READ, label='read lock hold'), Patch(color=C_WAIT, label='read lock wait')],
           loc='upper right', ncol=4, frameon=False, fontsize=8)
fig.suptitle('Campaign B measured timeline (DESCRIPTIVE)', x=0.01, ha='left', fontsize=11, color=INK)
fig.tight_layout(rect=(0, 0, 1, 0.95))
fig.savefig(out_png, dpi=150)
