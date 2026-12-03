#!/usr/bin/env python3
"""Chunked validation of the cleaned export and creation of before/after DQ table."""
import json
from pathlib import Path
from collections import Counter
import pandas as pd
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
raw_profile=json.loads((ROOT/'data/processed/cleaning_profile.json').read_text(encoding='utf-8'))
clean=ROOT/'data/processed/ecommerce-transactions-cleaned.csv'
nulls=Counter(); n=0; rows=0; ret=0; min_discount=1e9; max_discount=-1e9
neg_final=neg_gst=neg_ship=bad_dates=0; max_price_formula_diff=0.0; unique_ids=set(); cats=Counter(); payments=Counter(); loyalty=Counter()
required_original={'transaction_id','user_id','product_id','product_category','sub_category','product_price','discount_percent','final_price','quantity','transaction_date','payment_mode','order_status','delivery_date','delivery_days','return_flag','return_reason','return_date','seller_rating','customer_rating','buyer_state','seller_state','customer_segment','gst_amount','shipping_cost','refund_amount','device_type','browser_type','session_duration_min','has_reviews','loyalty_member'}
headers=pd.read_csv(clean,nrows=0).columns.tolist()
for ch in pd.read_csv(clean,chunksize=100_000,low_memory=False):
    n+=len(ch); nulls.update(ch.isna().sum().to_dict()); ret+=int(ch.return_flag.sum())
    min_discount=min(min_discount,float(ch.discount_percent.min())); max_discount=max(max_discount,float(ch.discount_percent.max()))
    neg_final+=int((ch.final_price<0).sum()); neg_gst+=int((ch.gst_amount<0).sum()); neg_ship+=int((ch.shipping_cost<0).sum())
    parsed_tx=pd.to_datetime(ch.transaction_date,errors='coerce'); parsed_del=pd.to_datetime(ch.delivery_date,errors='coerce')
    bad_dates+=int((parsed_del<parsed_tx).sum())
    diff=(ch.final_price-ch.product_price*(1-ch.discount_percent/100)).abs().max()
    max_price_formula_diff=max(max_price_formula_diff,float(diff))
    unique_ids.update(ch.transaction_id.dropna().astype(str).tolist())
    cats.update(ch.product_category.value_counts().to_dict()); payments.update(ch.payment_mode.value_counts().to_dict()); loyalty.update(ch.loyalty_member.value_counts().to_dict())

comparison=[]
for col in headers:
    before=int(raw_profile['raw_null_counts'].get(col,0))
    after=int(nulls.get(col,0))
    comparison.append({'column':col,'missing_before':before,'missing_before_pct':before/raw_profile['row_count_raw']*100,
                       'missing_after':after,'missing_after_pct':after/n*100})
pd.DataFrame(comparison).to_csv(ROOT/'data/processed/data_quality_before_after.csv',index=False)
validation={
    'cleaned_rows':n,'unique_transaction_ids':len(unique_ids),'column_count':len(headers),
    'original_columns_preserved':required_original.issubset(set(headers)),
    'derived_columns':sorted(set(headers)-required_original),
    'return_count':ret,'return_rate':ret/n,
    'discount_min':min_discount,'discount_max':max_discount,
    'negative_final_price_rows':neg_final,'negative_gst_rows':neg_gst,'negative_shipping_rows':neg_ship,
    'delivery_before_transaction_rows':bad_dates,
    'max_abs_final_price_formula_difference':max_price_formula_diff,
    'missing_values_after_cleaning':{k:int(v) for k,v in nulls.items() if v},
    'category_counts':dict(cats),'payment_mode_counts':dict(payments),'loyalty_counts':dict(loyalty),
    'checks_passed':{
        'row_count_is_2m':n==2_000_000,
        'transaction_ids_unique':len(unique_ids)==n,
        'original_30_columns_preserved':required_original.issubset(set(headers)),
        'discounts_in_valid_range':min_discount>=0 and max_discount<=100,
        'no_negative_final_price':neg_final==0,
        'no_negative_gst':neg_gst==0,
        'no_negative_shipping':neg_ship==0,
        'no_delivery_before_transaction':bad_dates==0,
        'final_price_reconciled':max_price_formula_diff<0.01,
    }
}
validation['all_checks_passed']=all(validation['checks_passed'].values())
(ROOT/'data/processed/validation_report.json').write_text(json.dumps(validation,indent=2),encoding='utf-8')
print(json.dumps({'all_checks_passed':validation['all_checks_passed'],'checks':validation['checks_passed'],'rows':n,'unique_ids':len(unique_ids),'max_price_diff':max_price_formula_diff},indent=2))
