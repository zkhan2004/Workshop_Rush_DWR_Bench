from __future__ import annotations
import argparse, json, sys
from pathlib import Path
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT))
from src.data_prep import generate_benchmark, generate_workshop_day
from src.agents import run_neuro_symbolic_pipeline
from src.evaluation import evaluate_plan

def main():
    p=argparse.ArgumentParser(description="Generate DWR-Bench and evaluate a reproducible sample.")
    p.add_argument("--days",type=int,default=2000); p.add_argument("--seed",type=int,default=20261214)
    p.add_argument("--evaluate-days",type=int,default=30,help="Number of days to solve; keep small for local runs.")
    p.add_argument("--output",default="data"); p.add_argument("--time-limit",type=int,default=5)
    a=p.parse_args(); days,jobs,manifest=generate_benchmark(a.output,a.days,a.seed)
    print("Generated:",json.dumps(manifest,indent=2))
    # Benchmark generation is separated from solving so the full 2,000-day suite is reproducible.
    rows=[]
    for _,meta in days.head(min(a.evaluate_days,len(days))).iterrows():
        b,bays,techs,_=generate_workshop_day(int(meta.seed),str(meta.regime),str(meta.day_id))
        outage=[meta.bay_down] if str(meta.bay_down) else []
        absent=[meta.absent_technician] if str(meta.absent_technician) else []
        try:
            res=run_neuro_symbolic_pipeline(b,bays,techs,outage,absent,use_llm=False,time_limit=a.time_limit)
            m=evaluate_plan(res["plan"],res["enriched_bookings"])
            rows.append({"day_id":meta.day_id,"regime":meta.regime,**m,"valid":res["verification"]["valid"],"solver_status":res["solver"]["status"]})
        except RuntimeError as e:
            print(e); print("Benchmark data generated; install OR-Tools to run solver evaluation."); break
    if rows:
        result=pd.DataFrame(rows); out=Path(a.output); result.to_csv(out/"benchmark_results_sample.csv",index=False)
        print(result.groupby("regime").agg(days=("day_id","count"),scheduled=("scheduled","mean"),escalated=("escalated","mean"),valid_rate=("valid","mean")).to_string())
if __name__=="__main__": main()
