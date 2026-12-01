"""Standalone English PNG/PDF figures from saved experimental results."""
import json
from datetime import datetime
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from .common import OUTPUT,plan
from ..research import epoch,utc
from .summarize import DOCS

COLORS=['#506680','#4BA59B','#E0A34A','#956CB4']
ARMS=['Continue','Generic review','Evidence review']
POLICIES=['No structural gate','Current gate','Gate + simulated repair','Simulated independent\ncheck + repair']
METHODS=['Frozen original','Rolling residuals','Adaptive residuals']
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'axes.spines.top':False,'axes.spines.right':False,'axes.titleweight':'bold','axes.labelcolor':'#334155','text.color':'#26364A','axes.edgecolor':'#CBD5E1','figure.facecolor':'white','savefig.facecolor':'white'})

def finish(fig,name,note):
    fig.text(.05,.025,note,fontsize=9,color='#64748B',va='bottom')
    fig.tight_layout(rect=[.02,.09,.98,.96])
    dest=DOCS/'figures';dest.mkdir(parents=True,exist_ok=True)
    for ext in ['png','pdf']:fig.savefig(dest/f'{name}.{ext}',dpi=190,bbox_inches='tight')
    plt.close(fig)

def agent():
    path=DOCS/'results/agent_summary.json'
    if not path.exists():return
    d=json.loads(path.read_text());arms=list(d['arms']);rows=[d['arms'][a] for a in arms]
    if len(rows)!=3:return
    x=np.arange(3);fig,axs=plt.subplots(1,2,figsize=(12.5,4.9))
    for ax,key,den,title in [(axs[0],'correct_fields','required_fields','Structured answer accuracy'),(axs[1],'task_pass','recorded','Complete-task pass rate')]:
        values=[r[key]/r[den]*100 for r in rows];ax.bar(x,values,color=COLORS[:3],width=.6)
        for i,(r,v) in enumerate(zip(rows,values)):ax.text(i,v+2,f'{r[key]}/{r[den]}\n{v:.1f}%',ha='center',fontsize=10)
        ax.set(ylim=(0,115),xticks=x,xticklabels=ARMS,title=title,ylabel='Percent');ax.set_yticks([0,25,50,75,100]);ax.grid(axis='y',alpha=.15);ax.set_axisbelow(True)
    finish(fig,'01_agent_accuracy','gpt-6.1-sol; 18 full-day research tasks × 3 repetitions per arm. All scheduled failures count.\nComplete-task pass additionally requires the prescribed status and existing evidence IDs; prose entailment is not scored.')
    fig,axs=plt.subplots(1,3,figsize=(13,4.9))
    for ax,key,title in [(axs[0],'median_seconds','Median completion time (s)'),(axs[1],'total_tools','Total tool attempts'),(axs[2],'trials_with_new_review_queries','Trials with new successful\nsecond-stage queries')]:
        vals=[r[key] or 0 for r in rows];ax.bar(x,vals,color=COLORS[:3],width=.6)
        for i,v in enumerate(vals):ax.text(i,v+max(vals+[1])*.04,f'{v:.1f}' if key=='median_seconds' else str(v),ha='center')
        ax.set(xticks=x,xticklabels=['Continue','Generic','Evidence'],title=title,ylim=(0,max(vals+[1])*1.22));ax.grid(axis='y',alpha=.15);ax.set_axisbelow(True)
    finish(fig,'02_agent_cost_and_followup','All arms receive two stages and the same maximum budget. Actual compute differs.\nA new successful query is a distinct tool operation/argument pair; it is not proof of an improved answer.')

def corruption():
    path=OUTPUT/'corruption/summary.json'
    if not path.exists():return
    d=json.loads(path.read_text())['policies'];policies=list(d);scenarios=list(d[policies[0]])
    labels={'clean':'Clean','random_1pct':'Silent deletion: 1%','random_5pct':'Silent deletion: 5%','random_10pct':'Silent deletion: 10%','known_gap_5m':'Declared gap: 5 min','known_gap_15m':'Declared gap: 15 min','known_gap_60m':'Declared gap: 60 min','duplicate':'Duplicate log','stale_20m':'Last 20 min missing','rpc_timeout':'RPC timeout','repair_unavailable':'Repair unavailable','verified_empty_batch':'Verified empty batch'}
    fig,axs=plt.subplots(1,2,figsize=(14,7.8))
    for ax,key,title,cmap in [(axs[0],'accepted','Forecast availability (%)','Blues'),(axs[1],'undetected_corruption','Undetected corrupt input accepted (%)','Oranges')]:
        values=np.array([[d[p][s][key]/d[p][s]['windows']*100 for p in policies] for s in scenarios])
        ax.imshow(values,vmin=0,vmax=100,cmap=cmap,aspect='auto')
        for i in range(len(scenarios)):
            for j in range(len(policies)):ax.text(j,i,f'{values[i,j]:.0f}',ha='center',va='center',color='white' if values[i,j]>65 else '#334155',fontsize=10)
        ax.set(xticks=range(4),xticklabels=POLICIES,yticks=range(len(scenarios)),yticklabels=[labels[s] for s in scenarios],title=title);ax.tick_params(axis='x',labelrotation=23,labelsize=9)
    finish(fig,'03_data_quality_gates','48 fixed historical windows per condition; original model and clean labels unchanged.\nRepair/independent-source responses are simulated from clean reference data. Availability alone is not correctness.')
    fig,axs=plt.subplots(1,2,figsize=(13,5.5));selected=[s for s in scenarios if s not in ['clean','verified_empty_batch']];x=np.arange(len(selected));p=policies[0]
    for ax,key,title in [(axs[0],'mae_bps','MAE on accepted forecasts'),(axs[1],'mean_point_deviation_bps','Mean change from clean point forecast')]:
        vals=[d[p][s].get(key) for s in selected];finite=[v for v in vals if v is not None];ceiling=max(finite+[1])*1.18
        ax.bar(x,[v if v is not None else 0 for v in vals],color=COLORS[0]);ax.set_ylim(0,ceiling)
        for i,v in enumerate(vals):
            if v is None:ax.text(i,ceiling*.03,'Rejected',rotation=90,ha='center',va='bottom',fontsize=8,color='#A55A51')
        if key=='mae_bps':ax.axhline(d[p]['clean']['mae_bps'],color=COLORS[1],linestyle='--',label='Clean input');ax.legend(frameon=False)
        ax.set(xticks=x,xticklabels=[labels[s] for s in selected],title=title,ylabel='Basis points');ax.tick_params(axis='x',labelrotation=65,labelsize=8);ax.grid(axis='y',alpha=.15);ax.set_axisbelow(True)
    finish(fig,'04_data_quality_forecast_effect','No-structural-gate comparator still retains finite-feature and price-age requirements.\nThese 48 previously examined hours diagnose sensitivity; they are not a new predictive holdout. Labels always come from clean data.')

def calibration():
    path=OUTPUT/'calibration/summary.json'
    if not path.exists():return
    d=json.loads(path.read_text());methods=list(d['methods']);rr=[d['methods'][m] for m in methods];x=np.arange(3)
    fig,axs=plt.subplots(1,3,figsize=(13.5,4.9))
    for ax,key,title,scale in [(axs[0],'coverage','Empirical interval coverage (%)',100),(axs[1],'mean_width_bps','Mean interval width (bps)',1),(axs[2],'interval_score','Mean interval score (lower is better)',1)]:
        values=np.array([r[key]*scale for r in rr]);bounds=np.array([r['day_block_bootstrap_95pct'][key] for r in rr])*scale
        ax.bar(x,values,color=COLORS[:3],width=.6);ax.errorbar(x,values,yerr=np.maximum(0,np.array([values-bounds[:,0],bounds[:,1]-values])),fmt='none',ecolor='#334155',capsize=4)
        for i,v in enumerate(values):ax.text(i,bounds[i,1]+max(bounds[:,1])*.035,f'{v:.1f}',ha='center',fontsize=10)
        ax.set(xticks=x,xticklabels=['Frozen','Rolling','Adaptive'],title=title,ylim=(0,max(bounds[:,1])*1.20));ax.grid(axis='y',alpha=.15);ax.set_axisbelow(True)
        if key=='coverage':ax.axhline(90,color='#A55A51',linestyle='--',label='90% nominal');ax.legend(loc='lower right',frameon=False)
    finish(fig,'05_interval_calibration','Frozen point model; seven scored UTC days: Nov 21–23 and 26–29. Bars: all eligible scored hours.\nError bars: 95% day-block bootstrap intervals (only seven blocks). Retrospective replay with a 15-minute label-availability buffer.')
    records=json.loads((OUTPUT/'calibration/predictions.json').read_text());fig,axs=plt.subplots(3,1,figsize=(13.5,9),sharex=True,sharey=True)
    for ax,method,label,color in zip(axs,methods,METHODS,COLORS):
        cfg=plan()['experiment_3'];lookup={epoch(r['decision_utc']):r for r in records if r['method']==method}
        ticks=list(range(epoch(cfg['test_start']),epoch(cfg['test_end']),3600))
        rows=[lookup.get(t,{}) for t in ticks];times=[datetime.fromisoformat(utc(t)) for t in ticks]
        values=lambda key:np.array([r.get(key) if r.get(key) is not None else np.nan for r in rows])
        ax.fill_between(times,values('lower'),values('upper'),color=color,alpha=.18,label='Prediction interval')
        ax.plot(times,values('actual'),color='#293749',linewidth=1,label='Realized next-hour volatility');ax.plot(times,values('point'),color=color,linewidth=1,label='Frozen point forecast')
        ax.axvspan(datetime.fromisoformat('2026-11-24T00:00:00+00:00'),datetime.fromisoformat('2026-11-26T00:00:00+00:00'),color='#AAAAAA',alpha=.2,label='Excluded from scoring')
        ax.set(title=label,ylabel='Volatility (bps)');ax.grid(alpha=.12)
    axs[0].legend(ncol=4,fontsize=9,loc='upper left');axs[-1].xaxis.set_major_formatter(mdates.DateFormatter('%b %d',tz=times[0].tzinfo))
    finish(fig,'06_forecast_intervals',f'216 nominal retrospective hourly decisions; {len(d["unavailable"])} unavailable hours remain gaps. Nov 24–25 are excluded from evaluation.\nAdaptive updates use only matured past outcomes. No point-model retraining or future-outcome tuning.')
    fig,ax=plt.subplots(figsize=(11,4.8))
    for method,label,color,style,size in zip(methods,METHODS,COLORS,['-o','-s','--o'],[6,8,5]):
        daily=d['methods'][method]['daily'];dates=list(daily);ax.plot(range(len(dates)),[daily[date]['coverage']*100 for date in dates],style,label=label,color=color,markersize=size)
    ax.axhline(90,color='#A55A51',linestyle='--',label='90% nominal');ax.set(xticks=range(len(dates)),xticklabels=[s[5:] for s in dates],ylim=(0,105),ylabel='Coverage (%)',xlabel='UTC date',title='Daily coverage reveals unstable periods');ax.legend(ncol=2,frameon=False);ax.grid(alpha=.15)
    finish(fig,'07_daily_interval_coverage','Retrospective replay; 24 nominal hours/day. Rolling and adaptive daily coverage values coincide in this run.\nSeven dependent day blocks limit long-run conclusions; nominal coverage is not a per-prediction guarantee.')

if __name__=='__main__':agent();corruption();calibration()
