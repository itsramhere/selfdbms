import json, sys, os, numpy as np
from collections import defaultdict
root = sys.argv[1]
agg = defaultdict(lambda: defaultdict(list))
for f in sorted(os.listdir(os.path.join(root, 'trials'))):
    if not f.endswith('.json'): continue
    t = json.load(open(os.path.join(root, 'trials', f))); res = t['result']; ps = res['phase_stats']
    key = f"{t['cell']}_{t['arm']}"
    W = res['coupling']['write_ops_per_sec']
    g = lambda n: ps.get(n, {}).get('mean_ns', 0) or 0
    cnt = lambda n: ps.get(n, {}).get('count', 0) or 0
    a = agg[key]
    a['chold'].append(g('commit_lock_hold')/1e3); a['chold_sd'].append(ps['commit_lock_hold']['sd_ns']/1e3)
    a['cwait'].append(g('commit_lock_wait')/1e3)
    a['c2f'].append(g('commit_to_flush_check')/1e3); a['fwait'].append(g('flush_check_lock_wait')/1e3)
    a['fhold'].append(g('flush_check_lock_hold')/1e3); a['fcount'].append(cnt('flush_check_lock_hold'))
    a['wout'].append(g('writer_outside_commit')/1e3)
    a['o_sd'].append(ps['reader_outside_lock']['sd_ns']/1e3); a['h_sd'].append(ps['read_lock_hold']['sd_ns']/1e3)
    a['rwait'].append(g('read_lock_wait')/1e3)
    cyc = 1e6/W
    excl = (g('commit_lock_hold') + cnt('flush_check_lock_hold')/max(1,cnt('commit_lock_hold'))*g('flush_check_lock_hold'))/1e3
    a['cycle'].append(cyc); a['duty'].append(excl/cyc)
    a['open_gap'].append(cyc - excl)
    a['wp50'].append(res['latency_write_nanos']['p50']/1e3); a['wp99'].append(res['latency_write_nanos']['p99']/1e3)
    a['cv'].append(res['coupling'].get('writer_share_cv'))
print('%-22s %7s %7s %6s %7s %6s %6s %6s %6s %7s %6s %6s %6s %6s'%('cell','cycle','chold','chsd','duty','gap','c2f','fhold','fcnt','wout','o_sd','rwait','wp50','wp99'))
for k in sorted(agg):
    a = {n: np.mean(v) for n, v in agg[k].items()}
    print('%-22s %7.1f %7.1f %6.1f %7.3f %6.1f %6.2f %6.1f %6.0f %7.2f %6.1f %6.1f %6.0f %6.0f'%(k,a['cycle'],a['chold'],a['chold_sd'],a['duty'],a['open_gap'],a['c2f'],a['fhold'],a['fcount'],a['wout'],a['o_sd'],a['rwait'],a['wp50'],a['wp99']))
