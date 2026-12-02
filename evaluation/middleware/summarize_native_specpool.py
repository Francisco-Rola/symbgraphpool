#!/usr/bin/env python3
"""Strict matched-state audit and per-sample timing statistics. No synthetic results."""
import argparse, csv, json, statistics
from collections import defaultdict
from pathlib import Path

def load(path, strategy):
    rows={}
    for line in Path(path).read_text().splitlines():
        if not line.strip(): continue
        r=json.loads(line)
        if r['strategy']!=strategy: raise ValueError(f'{path}: unexpected strategy {r["strategy"]}')
        key=(r['dataset'],r['workers'],r['sample'],r['block_number'])
        if key in rows: raise ValueError(f'{path}: duplicate {key}')
        if r.get('serial_equivalent') is not True: raise ValueError(f'{path}: state mismatch {key}')
        rows[key]=r
    if not rows: raise ValueError(f'{path}: empty results')
    return rows

def validate_design(rows, blocks, tx, samples, workers):
    ds={k[0] for k in rows}; groups=defaultdict(set)
    for (dataset, w, sample, block), r in rows.items():
        if r['transactions']!=tx: raise ValueError('wrong transaction count')
        groups[w,sample].add(block)
    if len(ds)!=1 or {w for w,s in groups}!=set(workers): raise ValueError('wrong dataset/workers')
    for w in workers:
        ss=[s for ww,s in groups if ww==w]
        if len(ss)!=samples or any(groups[w,s]!=set(range(1,blocks+1)) for s in ss): raise ValueError(f'wrong samples/blocks for {w}')

BASELINE_STRATEGIES = {'serial-reference':'cosmos-wasmd-direct-serial', 'blockstm':'cosmos-wasmd-block-stm', 'ariafb':'cosmos-wasmd-aria-fb', 'vegeta':'cosmos-wasmd-vegeta'}

def check_match(ref, rows, mode):
    if set(ref)!=set(rows): raise ValueError(f'{mode}: missing/extra records')
    for key,r in rows.items():
        a=ref[key]
        if mode not in BASELINE_STRATEGIES and r.get('middleware_planner')!=mode: raise ValueError(f'{mode}: wrong planner at {key}')
        for field in ('transactions','serial_commit_hash','serial_commit_version','evaluator_sha256','compute_scale','go_iterations_per_nano','iavl_cache_size','iavl_sync_pruning'):
            if field not in r or field not in a or r[field]!=a[field]: raise ValueError(f'{mode}: unmatched {field} at {key}')
        if r.get('historical_serial_nanos',r['matched_serial_nanos']) != a['matched_serial_nanos']: raise ValueError(f'{mode}: canonical serial timing mismatch at {key}')
        if mode not in BASELINE_STRATEGIES and r['matched_serial_nanos'] != a['matched_serial_nanos']: raise ValueError(f'{mode}: matched serial timing mismatch at {key}')
        if not r['serial_commit_hash'] or r['matched_serial_nanos']<=0: raise ValueError('missing commit or timing')
        if r['post_consensus_nanos']<=0 or r['strategy_total_nanos']<=0: raise ValueError('bad timing')
        if mode not in BASELINE_STRATEGIES and r.get('reused_transactions',0)+r['reexecutions']!=r['transactions']: raise ValueError('inconsistent reuse accounting')

def safe_ratio(a,b): return a/b if b else None

def summarize(rows, mode):
    groups=defaultdict(list)
    for (ds,w,s,b),r in rows.items(): groups[ds,w,s].append(r)
    for (ds,w,s),rs in sorted(groups.items()):
        rs.sort(key=lambda r:r['block_number'])
        total=lambda f: sum(r.get(f,0) for r in rs)
        serial=sum(r.get('historical_serial_nanos',r['matched_serial_nanos']) for r in rs); pre=total('pre_consensus_nanos'); post=total('post_consensus_nanos'); tx=total('transactions')
        out=dict(dataset=ds,mode=mode,workers=w,sample=s,blocks=len(rs),transactions=tx,serial_ms=serial/1e6,pre_ms=pre/1e6,post_ms=post/1e6,total_ms=total('strategy_total_nanos')/1e6,planning_ms=total('symb_plan_nanos')/1e6,acquisition_ms=total('conflict_analysis_nanos')/1e6,feedback_ms=(total('symb_feedback_build_nanos')+total('symb_rust_feedback_nanos'))/1e6,validation_ms=total('validation_nanos')/1e6,replay_ms=total('replay_execution_nanos')/1e6,post_speedup=serial/post,reuse_fraction=total('reused_transactions')/tx,replays=total('reexecutions'),attempts=total('execution_attempts'),mean_dag_parallelism=statistics.mean(r.get('symb_dag_parallelism',0) for r in rs),mean_logical_edges=total('symb_logical_candidate_edges')/len(rs),mean_oracle_edges=total('symb_oracle_conflict_edges')/len(rs) if all(r.get('symb_oracle_measured', True) for r in rs) else None)
        out['oracle_ms']=total('symb_oracle_nanos')/1e6 if all(r.get('symb_oracle_measured', True) for r in rs) else None
        out['feedback_observations']=total('symb_feedback_observations') if all('symb_feedback_observations' in r for r in rs) else None
        deferred=[r.get('symb_feedback_after_commit',False) for r in rs]
        if any(deferred) and not all(deferred): raise ValueError('mixed feedback lifecycle')
        after=[]
        if all(deferred):
            for r in rs:
                duration=r['symb_feedback_after_commit_nanos']
                phase=sum(r.get(k,0) for k in ('symb_feedback_build_nanos','symb_rust_feedback_nanos'))
                if duration<=0 or duration<phase or r['symb_precommit_wall_nanos']+duration!=r['strategy_total_nanos']:
                    raise ValueError('invalid post-commit feedback accounting')
                if r['symb_feedback_pre_build_nanos']+r['symb_feedback_post_build_nanos']!=r.get('symb_feedback_build_nanos',0): raise ValueError('feedback split mismatch')
                after.append(duration)
        elif not (total('symb_feedback_build_nanos')+total('symb_rust_feedback_nanos')):
            after=[0]*len(rs)
        out['feedback_after_commit']=all(deferred)
        out['after_commit_feedback_ms']=sum(after)/1e6 if after else None
        for label,window in [('0ms',lambda r:0),('100ms',lambda r:1e8),('300ms',lambda r:3e8),('1000ms',lambda r:1e9),('2000ms',lambda r:2e9),('025serial',lambda r:.25*r.get('historical_serial_nanos',r['matched_serial_nanos'])),('05serial',lambda r:.5*r.get('historical_serial_nanos',r['matched_serial_nanos'])),('1serial',lambda r:r.get('historical_serial_nanos',r['matched_serial_nanos']))]:
            tail=sum(r['post_consensus_nanos']+max(0,r.get('pre_consensus_nanos',0)-window(r)) for r in rs)
            out['tail_ms_'+label]=tail/1e6;out['tail_speedup_'+label]=serial/tail
            out['tail_feedback_ms_'+label]=(tail+total('symb_feedback_build_nanos')+total('symb_rust_feedback_nanos'))/1e6
            # Existing columns retain their historical definitions. The new
            # column charges the preceding update to the next window.
            between=sum(r['post_consensus_nanos']+max(0,r.get('pre_consensus_nanos',0)+delay-window(r)) for r,delay in zip(rs,[0]+after[:-1])) if after else None
            out['tail_between_blocks_ms_'+label]=between/1e6 if between is not None else None
            out['tail_between_blocks_speedup_'+label]=serial/between if between else None
        candidate=[r.get('candidate_pairs_measured',False) for r in rs]
        if any(candidate) and not all(candidate): raise ValueError('partial candidate diagnostics')
        for k in ('candidate_tp','candidate_fp','candidate_fn'):
            out[k]=total(k) if all(candidate) else None
        measured=[r.get('schedule_pairs_measured',False) for r in rs]
        if any(measured) and not all(measured): raise ValueError('partial diagnostics')
        tp,fp,fn=(total(k) for k in ('schedule_tp','schedule_fp','schedule_fn'))
        out.update(schedule_tp=tp if all(measured) else None,schedule_fp=fp if all(measured) else None,schedule_fn=fn if all(measured) else None,schedule_precision=safe_ratio(tp,tp+fp) if all(measured) else None,schedule_recall=safe_ratio(tp,tp+fn) if all(measured) else None)
        # Only the no-feedback pair-diagnostic run evaluates the history-only predictor.
        history = [r for r in rs if r.get('history_measured', False)]
        if history and len(history) != len(rs): raise ValueError('partial history diagnostics')
        for suffix, subset in [('', history), ('_warm', [r for r in history if r['block_number']>1])]:
            htp,hfp,hfn=(sum(r.get(k,0) for r in subset) for k in ('history_tp','history_fp','history_fn'))
            out.update({f'history_tp{suffix}':htp if subset else None, f'history_fp{suffix}':hfp if subset else None,
                        f'history_fn{suffix}':hfn if subset else None,
                        f'history_precision{suffix}':safe_ratio(htp,htp+hfp) if subset else None,
                        f'history_recall{suffix}':safe_ratio(htp,htp+hfn) if subset else None,
                        f'history_hit_fraction{suffix}':safe_ratio(sum(r.get('history_hits',0) for r in subset),sum(r['transactions'] for r in subset)) if subset else None})
        yield out

def main():
    p=argparse.ArgumentParser();p.add_argument('--serial',required=True);p.add_argument('--expected-blocks',type=int,required=True);p.add_argument('--expected-tx',type=int,required=True);p.add_argument('--expected-samples',type=int,required=True);p.add_argument('--workers',required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('inputs',nargs='+');a=p.parse_args()
    ref=load(a.serial,'cosmos-wasmd-direct-serial');validate_design(ref,a.expected_blocks,a.expected_tx,a.expected_samples,list(map(int,a.workers.split(','))))
    out=[]
    for arg in a.inputs:
        mode,path=arg.split('=',1);rows=load(path,BASELINE_STRATEGIES.get(mode,'cosmos-wasmd-symbgraph-rust'));check_match(ref,rows,mode);out.extend(summarize(rows,mode))
    with a.output.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(out[0]));w.writeheader();w.writerows(out)
    print(f'Validated matched states, wrote {a.output}')
if __name__=='__main__': main()
