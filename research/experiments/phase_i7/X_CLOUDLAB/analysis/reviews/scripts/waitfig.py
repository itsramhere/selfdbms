"""DESCRIPTIVE figure: pooled read-lock wait distribution by arm, per entry (from descriptive_waits.json)."""
import json, sys, numpy as np, matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
d = json.load(open(sys.argv[1]))['pooled']
edges = np.linspace(-3, 4, 71); mid = (edges[:-1] + edges[1:]) / 2
entries = sorted({k.rsplit('_', 1)[0] for k in d})
fig, axes = plt.subplots(2, 2, figsize=(10, 6), sharex=True)
for ax, e in zip(axes.flat, entries):
    for arm, col, lab in (('A', '#3b5bdb', 'CoarseLock (A)'), ('AMIN', '#e8590c', 'Lease (AMIN)')):
        h = np.array(d[f'{e}_{arm}']['hist_log10_us'], float); h /= h.sum()
        ax.step(mid, h, where='mid', color=col, lw=1.6, label=lab)
    ax.set_title(e, loc='left', fontsize=10, color='#1f2328')
    ax.set_xticks(range(-3, 5)); ax.set_xticklabels(['1 ns', '10 ns', '100 ns', '1 us', '10 us', '100 us', '1 ms', '10 ms'], fontsize=7)
    ax.grid(color='#d0d7de', lw=.6); ax.set_axisbelow(True)
    for s in ('top', 'right'): ax.spines[s].set_visible(False)
axes[0, 0].legend(frameon=False, fontsize=8)
fig.supxlabel('read-lock wait (lock_enter to lock_acquired), log scale', fontsize=9)
fig.supylabel('share of reads per bin', fontsize=9)
fig.suptitle('Campaign B read-lock wait by arm, pooled over 15 traced trials (DESCRIPTIVE)', x=.01, ha='left', fontsize=11)
fig.tight_layout(); fig.savefig(sys.argv[2], dpi=150)
