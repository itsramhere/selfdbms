import json, math, sys
import numpy as np
from scipy import stats
m = json.load(open(sys.argv[1]))
print('cell | R | W | hold | hold range | free | mem | C | Q | sdlogR | hold/commit us | wal_sync us | largest fsync ms (max/mean) | n>=25ms | dropped')
for c, v in m['cells'].items():
    print(f"{c} | {v['R']:.0f} | {v['W']:.1f} | {v['hold']:.4f} | {v['hold_min']:.4f}-{v['hold_max']:.4f} | {v['free']:.4f} | {v['mem']:.4f} | {v['capacity']:.0f} | {v['Q']:.3f} | {v['sd_logR']:.4f} | {v['hold_per_commit_ns']/1e3:.1f} | {v['phases']['wal_sync']/1e3:.1f} | {v['largest_fsync_ns']/1e6:.3f}/{v['largest_fsync_ns_mean']/1e6:.3f} | {v['fsync_ge25']} | {v['commits_dropped']} | {v['R_alt_maxreldiff']:.2e} | {v['final_sstables']}")
