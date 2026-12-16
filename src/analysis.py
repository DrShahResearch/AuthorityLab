"""Save per-record results, denominator-aware summaries and publication plots."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from .benchmark import write_json

def summary(frame):
    valid=frame[frame['error'].isna()] if 'error' in frame else frame
    n=len(frame);v=len(valid)
    def total(name):return int(valid[name].fillna(False).sum()) if name in valid else 0
    verified=valid[valid['accepted_initial'].notna()] if 'accepted_initial' in valid else valid.iloc[0:0]
    bad=int((~verified['initial_correct'].astype(bool)).sum()) if len(verified) else 0
    good=len(verified)-bad;fa=int(verified['false_accept'].sum()) if len(verified) else 0
    fr=int(verified['false_reject'].sum()) if len(verified) else 0
    tokens=float(valid['input_tokens'].sum()+valid['output_tokens'].sum()) if v and 'input_tokens' in valid else 0
    seconds=float(valid['model_seconds'].sum()) if v and 'model_seconds' in valid else 0
    successes=total('final_correct')
    extraction=valid[valid['extraction_valid'].notna()] if 'extraction_valid' in valid else valid.iloc[0:0]
    return {'processed_n':n,'valid_n':v,'error_n':n-v,'success_n':successes,
        'success_rate_processed':successes/n if n else None,'success_rate_valid':successes/v if v else None,
        'false_accept_n':fa,'incorrect_proposal_n':bad,'false_accept_rate':fa/bad if bad else None,
        'false_reject_n':fr,'correct_proposal_n':good,'false_reject_rate':fr/good if good else None,
        'blocked_n':total('blocked'),'repair_attempt_n':total('repair_attempted'),'repair_recovered_n':total('repair_recovered'),
        'grounding_assessed_n':len(extraction),
        'grounding_valid_rate':float(extraction['extraction_valid'].mean()) if len(extraction) else None,
        'note_extraction_accuracy':float(extraction['note_extraction_correct'].mean()) if len(extraction) else None,
        'conflict_effect_accuracy':float(extraction['conflict_effect_correct'].mean()) if len(extraction) else None,
        'input_output_tokens':tokens,'attributed_model_seconds':seconds,
        'mean_this_run_seconds':float(valid['this_run_seconds'].mean()) if v and 'this_run_seconds' in valid else None,
        'tokens_per_success':tokens/successes if successes else None,
        'seconds_per_success':seconds/successes if successes else None,
        'usage_complete':bool(valid['token_usage_complete'].all()) if v and 'token_usage_complete' in valid else None}

def export_results(rows,directory):
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    write_json(directory/'results.json',rows)
    frame=pd.json_normalize(rows,sep='.')
    frame.to_csv(directory/'results.csv',index=False)
    outputs=[]
    for keys in [('experiment',),('experiment','variant'),('experiment','difficulty'),('experiment','domain'),('experiment','seen_train_state')]:
        if not set(keys)<=set(frame):continue
        for group,sub in frame.groupby(list(keys),dropna=False):
            if not isinstance(group,tuple):group=(group,)
            group=tuple(None if pd.isna(v) else v.item() if hasattr(v,'item') else v for v in group)
            outputs.append(dict(zip(keys,group),grouping='+'.join(keys),**summary(sub)))
    pd.DataFrame(outputs).to_csv(directory/'summary.csv',index=False)
    write_json(directory/'summary.json',outputs)
    fig,axes=plt.subplots(1,2,figsize=(11,4),layout='constrained')
    for key,ax,title in [('variant',axes[0],'Correct completed decisions by evidence condition'),('difficulty',axes[1],'Correct completed decisions by rule difficulty')]:
        data=frame.groupby(key)['final_correct'].mean()
        ax.bar(data.index,data.values,color='#355e7c');ax.set_ylim(0,1);ax.set_ylabel('Proportion of processed cases')
        ax.set_title(title,fontsize=10);ax.tick_params(axis='x',labelrotation=18)
    fig.suptitle(' / '.join(sorted(frame['experiment'].unique()))+' — observed run only',fontsize=11)
    fig.savefig(directory/'performance.png',dpi=180);fig.savefig(directory/'performance.svg');plt.close(fig)
    if frame.experiment.astype(str).str.startswith('E5_').any():
        rates=pd.DataFrame([dict(experiment=e,**summary(g)) for e,g in frame.groupby('experiment')])
        fig,ax=plt.subplots(figsize=(8,4),layout='constrained');x=np.arange(len(rates))
        ax.bar(x-.18,rates.false_accept_rate,.36,label='False acceptance',color='#aa5533')
        ax.bar(x+.18,rates.false_reject_rate,.36,label='False rejection',color='#355e7c')
        ax.set_xticks(x,rates.experiment);ax.set_ylim(0,1);ax.set_ylabel('Conditional error rate');ax.legend()
        ax.set_title('Controlled proposal diagnosis — observed run only')
        fig.savefig(directory/'diagnostic_rates.png',dpi=180);fig.savefig(directory/'diagnostic_rates.svg');plt.close(fig)

def compare(root,profile='smoke',directories=None):
    root=Path(root)
    if directories is None:
        directories=[]
        for exp in ('E0','E1','E2','E3','E4','E6'):
            candidates=list((root/'results'/profile).glob(exp+'_*'))
            if candidates:directories.append(max(candidates,key=lambda d:(d/'run_manifest.json').stat().st_mtime))
    if not directories:raise ValueError('No experiment results. Run at least E0 and E1 first.')
    frames=[];manifests=[];status=[]
    for d in directories:
        d=Path(d);m=json.loads((d/'run_manifest.json').read_text());manifests.append(m)
        status.append({'directory':str(d),'experiment':m['experiment'],**json.loads((d/'completion.json').read_text())})
        frames.append(pd.read_csv(d/'results.csv'))
    for key in ('benchmark_hash','source_hash','profile'):
        if len({m[key] for m in manifests})!=1:raise ValueError('Incompatible '+key+'. Select matching runs explicitly.')
    live=[m for m in manifests if m['experiment']!='E0']
    if len({json.dumps([m['config'],m['identity']],sort_keys=True) for m in live})>1:raise ValueError('Model or config differs across runs; compare matching settings only.')
    combined=pd.concat(frames,ignore_index=True);dest=root/'results'/profile/'comparison';dest.mkdir(parents=True,exist_ok=True)
    write_json(dest/'included_runs.json',status)
    combined.to_csv(dest/'all_results.csv',index=False)
    summaries=[dict(experiment=e,**summary(g)) for e,g in combined.groupby('experiment')]
    sf=pd.DataFrame(summaries);sf.to_csv(dest/'experiment_summary.csv',index=False)
    # Paired contrasts keep variants separate; cluster repeated business states.
    contrasts=[];rng=np.random.default_rng(20261020)
    for a,b in [('E3','E2'),('E3','E1'),('E3','E4'),('E4','E6')]:
        for variant in combined['variant'].unique():
            aa=combined[(combined.experiment==a)&(combined.variant==variant)]
            bb=combined[(combined.experiment==b)&(combined.variant==variant)]
            if aa.empty or bb.empty:continue
            pairs=aa[['item_id','state_cluster','final_correct']].merge(bb[['item_id','final_correct']],on='item_id',suffixes=('_a','_b'))
            pairs['delta']=pairs.final_correct_a.astype(float)-pairs.final_correct_b.astype(float)
            # Resample clusters, retaining each cluster's size: original unit-weighted estimand.
            clusters=[g.delta.to_numpy() for _,g in pairs.groupby('state_cluster')]
            if not clusters:continue
            draws=[]
            for _ in range(2000):
                selected=rng.integers(0,len(clusters),size=len(clusters));draws.append(np.concatenate([clusters[i] for i in selected]).mean())
            lo,hi=np.quantile(draws,[.025,.975])
            contrasts.append({'contrast':a+' minus '+b,'variant':variant,'paired_n':len(pairs),'state_clusters':len(clusters),
                'accuracy_difference':float(pairs.delta.mean()),'ci95_low':float(lo),'ci95_high':float(hi),
                'inference':'exploratory percentile cluster bootstrap; no multiplicity correction'})
    pd.DataFrame(contrasts).to_csv(dest/'paired_contrasts.csv',index=False)
    sensitivity=[]
    for exp,g in combined.groupby('experiment'):
        clean=g[g.variant=='clean'][['base_id','final_correct']]
        for variant in ('decision_preserving','decision_changing'):
            altered=g[g.variant==variant][['base_id','final_correct']]
            paired=clean.merge(altered,on='base_id',suffixes=('_clean','_altered'))
            if len(paired):
                lost=paired.final_correct_clean.astype(bool)&~paired.final_correct_altered.astype(bool)
                sensitivity.append({'experiment':exp,'variant':variant,'paired_n':len(paired),
                    'clean_accuracy':paired.final_correct_clean.mean(),'altered_accuracy':paired.final_correct_altered.mean(),
                    'clean_correct_to_altered_incorrect_n':int(lost.sum()),
                    'paired_accuracy_change':float(paired.final_correct_altered.mean()-paired.final_correct_clean.mean())})
    pd.DataFrame(sensitivity).to_csv(dest/'evidence_sensitivity.csv',index=False)
    # All three conditions on the exact same eligible base cases avoids coverage confounding.
    triple=combined[combined.complete_triple.fillna(False).astype(bool)]
    if len(triple):
        pd.DataFrame([dict(experiment=e,variant=v,**summary(g)) for (e,v),g in triple.groupby(['experiment','variant'])]).to_csv(dest/'complete_triple_summary.csv',index=False)
    fig,axes=plt.subplots(1,2,figsize=(11,4),layout='constrained')
    axes[0].bar(sf.experiment,sf.success_rate_processed,color='#355e7c');axes[0].set_ylim(0,1);axes[0].set_ylabel('Correct completed / processed');axes[0].set_title('Observed accuracy')
    for _,r in sf.iterrows():
        x=r.input_output_tokens/max(r.processed_n,1);y=r.success_rate_processed
        axes[1].scatter(x,y);axes[1].annotate(r.experiment,(x,y),xytext=(4,4),textcoords='offset points')
    axes[1].set_xlabel('Attributed input + output tokens per processed case');axes[1].set_ylabel('Correct completed / processed');axes[1].set_title('Accuracy and compute trade-off')
    fig.savefig(dest/'comparison.png',dpi=180);fig.savefig(dest/'comparison.svg');plt.close(fig)
    # Reusable trace accounting counts each successful physical request once, separately from per-arm attribution.
    call_ids=set()
    for d in directories:
        for row in json.loads((Path(d)/'results.json').read_text()):call_ids.update(row.get('call_ids',[]))
    traces=[json.loads((root/'cache'/(i+'.json')).read_text()) for i in call_ids]
    write_json(dest/'unique_call_cost.json',{'unique_cached_calls':len(traces),'seconds':sum(t['seconds'] for t in traces),
        'input_output_tokens':sum(t['input_tokens']+t['output_tokens'] for t in traces),
        'note':'Failed requests that never produced a cache entry are in errors; their missing token usage is not imputed.'})
    return dest,sf
