#!/usr/bin/env python3
"""End-to-end EDA, statistical tests, chart exports and quantified scenarios."""
from __future__ import annotations
import argparse, json, math, warnings
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from scipy.stats import chi2_contingency, pointbiserialr, pearsonr, mannwhitneyu
warnings.filterwarnings('ignore', category=FutureWarning)

CURRENCY = lambda x: f"₹{x:,.0f}"


def load_clean(path: Path) -> pd.DataFrame:
    dtypes = {
        'transaction_id': 'string', 'product_id': 'string',
        'product_category': 'category', 'sub_category': 'category',
        'payment_mode': 'category', 'order_status': 'category',
        'return_reason': 'category', 'buyer_state': 'category', 'seller_state': 'category',
        'customer_segment': 'category', 'device_type': 'category', 'browser_type': 'category',
        'loyalty_member': 'category', 'user_id': 'Int32', 'quantity': 'Int16',
        'discount_percent': 'float32', 'return_flag': 'int8', 'has_reviews': 'int8',
        'cross_state_order': 'int8'
    }
    df = pd.read_csv(path, dtype=dtypes, parse_dates=['transaction_date', 'delivery_date', 'return_date'], low_memory=False)
    return df


def save_csv(df, path):
    path.parent.mkdir(parents=True, exist_ok=True); df.to_csv(path, index=False)


def chart_bar(series, title, ylabel, path, horizontal=False, rotate=0, fmt=None):
    fig, ax = plt.subplots(figsize=(9, 5.2))
    if horizontal:
        series.sort_values().plot(kind='barh', ax=ax)
    else:
        series.plot(kind='bar', ax=ax)
        if rotate: ax.tick_params(axis='x', rotation=rotate)
    ax.set_title(title, weight='bold', pad=12); ax.set_ylabel(ylabel); ax.set_xlabel('')
    ax.grid(axis='x' if horizontal else 'y', alpha=.25); ax.spines[['top','right']].set_visible(False)
    if fmt:
        for p in ax.patches:
            val=p.get_width() if horizontal else p.get_height()
            label=fmt(val)
            if horizontal: ax.text(val, p.get_y()+p.get_height()/2, ' '+label, va='center', fontsize=8)
            else: ax.text(p.get_x()+p.get_width()/2, val, label, ha='center', va='bottom', fontsize=8, rotation=0)
    fig.tight_layout(); fig.savefig(path, dpi=160, bbox_inches='tight'); plt.close(fig)


def run_eda(cleaned_path: str, profile_path: str, outdir: str):
    output = Path(outdir); charts = output / 'visualizations'; tables = output / 'data' / 'analysis'
    charts.mkdir(parents=True, exist_ok=True); tables.mkdir(parents=True, exist_ok=True)
    for subdir in ['return_analysis','delivery_analysis','payment_analysis','regional_analysis','category_analysis','customer_analysis','time_series']:
        (charts / subdir).mkdir(parents=True, exist_ok=True)
    df = load_clean(Path(cleaned_path))
    with open(profile_path, encoding='utf-8') as f: profile=json.load(f)
    n=len(df); returned=int(df.return_flag.sum()); total_revenue=float(df.revenue_incl_gst.sum())
    total_order_value=float(df.order_value.sum()); refunds=float(df.loc[df.return_flag.eq(1), 'refund_amount'].fillna(0).sum())
    metrics={
        'rows_cleaned':n, 'unique_transactions':int(df.transaction_id.nunique()),
        'unique_customers':int(df.user_id.nunique()), 'return_count':returned,
        'return_rate':returned/n, 'revenue_incl_gst_total':total_revenue,
        'merchandise_value_total':total_order_value, 'recorded_refund_value_total':refunds,
        'average_order_value_incl_gst':total_revenue/n,
        'date_min':str(df.transaction_date.min().date()), 'date_max':str(df.transaction_date.max().date()),
        'payment_mode_unknown_rate':float(df.payment_mode.astype('string').eq('Unknown').mean()),
        'loyalty_unknown_rate':float(df.loyalty_member.astype('string').eq('Unknown').mean()),
        'delivery_date_missing_rate':float(df.delivery_date.isna().mean()),
        'delivery_days_available':int(df.delivery_days.notna().sum()),
        'delivery_7d_proxy_rate':float(df.delivery_within_7d_proxy.mean()),
        'on_time_sla_computable':False,
        'true_profit_margin_computable':False,
    }

    # Return analytics
    ret_cat=df.groupby('product_category', observed=True).agg(transactions=('transaction_id','nunique'),returns=('return_flag','sum'),revenue=('revenue_incl_gst','sum'),refund_value=('refund_amount','sum')).reset_index()
    ret_cat['return_rate']=ret_cat.returns/ret_cat.transactions
    ret_cat=ret_cat.sort_values('return_rate',ascending=False)
    ret_reason=(df[df.return_flag.eq(1)].groupby(['product_category','return_reason'], observed=True).size().rename('returns').reset_index().sort_values('returns',ascending=False))
    ret_state=df.groupby('buyer_state',observed=True).agg(transactions=('transaction_id','nunique'),returns=('return_flag','sum')).reset_index()
    ret_state['return_rate']=ret_state.returns/ret_state.transactions
    seller_corr=pointbiserialr(df.return_flag.astype(float), df.seller_rating.astype(float))
    ret_by_rating=(df.assign(rating_band=pd.cut(df.seller_rating,[0,2,3,4,5],labels=['1-2','2-3','3-4','4-5'],include_lowest=True))
                   .groupby('rating_band',observed=True).return_flag.agg(['count','mean']).reset_index())
    ret_days=df.loc[df.return_flag.eq(1),'return_lead_days'].dropna()
    return_day_stats={'n_with_return_date':int(len(ret_days)), 'median_days':float(ret_days.median()) if len(ret_days) else None,
                      'p80_days':float(ret_days.quantile(.8)) if len(ret_days) else None,
                      'share_within_30d':float((ret_days<=30).mean()) if len(ret_days) else None}

    # Delivery analytics - use a transparent 7-day proxy, not a claimed SLA.
    delivered=df[df.delivery_days.notna()].copy()
    del_state=delivered.groupby('buyer_state',observed=True).agg(deliveries=('transaction_id','nunique'),avg_delivery_days=('delivery_days','mean'),median_delivery_days=('delivery_days','median'),within_7d_proxy=('delivery_within_7d_proxy','mean')).reset_index()
    del_cat=delivered.groupby('product_category',observed=True).delivery_days.agg(['count','mean','median']).reset_index().rename(columns={'count':'deliveries','mean':'avg_delivery_days','median':'median_delivery_days'})
    cross=delivered.groupby('cross_state_order').delivery_days.agg(['count','mean','median','std']).reset_index()
    monthly=delivered.assign(month=delivered.transaction_date.dt.to_period('M').astype(str),monsoon=delivered.transaction_date.dt.month.isin([6,7,8,9])).groupby('monsoon').delivery_days.agg(['count','mean','median']).reset_index()
    monsoon_on=delivered.loc[delivered.transaction_date.dt.month.isin([6,7,8,9]),'delivery_days']
    non_monsoon=delivered.loc[~delivered.transaction_date.dt.month.isin([6,7,8,9]),'delivery_days']
    monsoon_test=mannwhitneyu(monsoon_on,non_monsoon,alternative='two-sided') if len(monsoon_on) and len(non_monsoon) else None
    delivery_rating_corr=pearsonr(delivered.delivery_days,delivered.customer_rating) if len(delivered)>2 else None

    # Payment analytics
    payment_all=df.payment_mode.astype('string').value_counts(dropna=False).rename_axis('payment_mode').reset_index(name='transactions')
    payment_all['share_all_transactions']=payment_all.transactions/n
    known=df[df.payment_mode.astype('string').ne('Unknown')]
    payment_known=known.groupby('payment_mode',observed=True).agg(transactions=('transaction_id','nunique'),return_rate=('return_flag','mean'),aov=('revenue_incl_gst','mean')).reset_index()
    payment_state=pd.crosstab(df.buyer_state,df.payment_mode.astype('string'),normalize='index')
    payment_segment=pd.crosstab(df.customer_segment,df.payment_mode.astype('string'),normalize='index')
    payment_device=pd.crosstab(df.device_type,df.payment_mode.astype('string'),normalize='index')
    cod_n=int(df.payment_mode.astype('string').eq('Cod').sum())
    annual_cod=cod_n/3
    cod_20pct=annual_cod*.20
    cod_savings_low=cod_20pct*50; cod_savings_high=cod_20pct*100

    # Regional / category performance
    region=df.groupby('buyer_state',observed=True).agg(transactions=('transaction_id','nunique'),customers=('user_id','nunique'),revenue=('revenue_incl_gst','sum'),avg_order_value=('revenue_incl_gst','mean'),returns=('return_flag','sum'),return_rate=('return_flag','mean'),avg_customer_rating=('customer_rating','mean'),avg_delivery_days=('delivery_days','mean')).reset_index().sort_values('revenue',ascending=False)
    category=df.groupby('product_category',observed=True).agg(transactions=('transaction_id','nunique'),revenue=('revenue_incl_gst','sum'),order_value=('order_value','sum'),returns=('return_flag','sum'),return_rate=('return_flag','mean'),avg_customer_rating=('customer_rating','mean'),avg_shipping_cost=('shipping_cost','mean'),gst=('gst_amount','sum')).reset_index().sort_values('revenue',ascending=False)
    shipping_by_cat=df.groupby('product_category',observed=True).shipping_cost.sum()
    category['shipping_cost_total']=category.product_category.map(shipping_by_cat).astype(float)
    category['pre_cogs_fulfilment_contribution']=category.order_value-category.shipping_cost_total
    # No COGS exists, so this is deliberately not called gross profit.

    # Customer segmentation / CLV / repeat purchase behavior.
    user_agg=df.groupby('user_id',dropna=True).agg(orders=('transaction_id','nunique'),clv_revenue=('revenue_incl_gst','sum'),first_purchase=('transaction_date','min'),last_purchase=('transaction_date','max')).reset_index()
    user_segment=(df.groupby('user_id',dropna=True).customer_segment.agg(lambda s:s.value_counts().index[0]).rename('segment').reset_index())
    user_agg=user_agg.merge(user_segment,on='user_id',how='left')
    seg_clv=user_agg.groupby('segment').agg(customers=('user_id','nunique'),avg_clv=('clv_revenue','mean'),median_clv=('clv_revenue','median'),repeat_customer_rate=('orders',lambda s:(s>1).mean()),avg_orders=('orders','mean')).reset_index()
    seg_txn=df.groupby('customer_segment',observed=True).agg(transactions=('transaction_id','nunique'),aov=('revenue_incl_gst','mean'),return_rate=('return_flag','mean'),rating=('customer_rating','mean')).reset_index()
    loyalty=df[df.loyalty_member.astype('string').ne('Unknown')].groupby('loyalty_member',observed=True).agg(transactions=('transaction_id','nunique'),aov=('revenue_incl_gst','mean'),return_rate=('return_flag','mean'),unique_customers=('user_id','nunique')).reset_index()
    device=df.groupby(['customer_segment','device_type'],observed=True).size().rename('transactions').reset_index()

    # Time series and seasonality
    df['month']=df.transaction_date.dt.to_period('M').astype(str)
    monthly_rev=df.groupby('month',observed=True).agg(transactions=('transaction_id','nunique'),revenue=('revenue_incl_gst','sum'),return_rate=('return_flag','mean')).reset_index().sort_values('month')
    yearly=df.assign(year=df.transaction_date.dt.year).groupby('year').agg(revenue=('revenue_incl_gst','sum'),transactions=('transaction_id','nunique')).reset_index()
    yearly['yoy_growth']=yearly.revenue.pct_change()
    month_season=df.assign(month_num=df.transaction_date.dt.month).groupby('month_num').revenue_incl_gst.agg(['sum','mean','count']).reset_index()
    month_season['month_name']=pd.to_datetime(month_season.month_num,format='%m').dt.strftime('%b')
    weekday=df.assign(day_type=np.where(df.transaction_date.dt.dayofweek>=5,'Weekend','Weekday')).groupby('day_type').agg(transactions=('transaction_id','nunique'),revenue=('revenue_incl_gst','sum'),aov=('revenue_incl_gst','mean')).reset_index()
    yearly_return=df.assign(year=df.transaction_date.dt.year).groupby('year').return_flag.mean().reset_index(name='return_rate')

    # Outlier and data-quality checks on the cleaned data, preserving source flags.
    anomaly={
        'product_price_over_500000':int(df['product_price_over_500k_flag'].sum()),
        'delivery_days_over_30':int((df.delivery_days>30).sum()),
        'session_duration_over_600_min':int(df['session_over_600_flag'].sum()),
        'zero_gst_rows_after_recalculation':int((df.gst_amount==0).sum()),
        'zero_gst_on_positive_taxable_base':int(((df.gst_amount==0) & ((df.final_price*df.quantity)>0)).sum()),
        'negative_shipping_cost_source_flagged':int(df['shipping_cost_negative_flag'].sum()),
        'negative_final_price_rows_after_cleaning':int((df.final_price<0).sum()),
        'discount_negative_source_flagged':int(df['discount_negative_flag'].sum()),
        'discount_over_100_source_flagged':int(df['discount_over_100_flag'].sum()),
        'delivery_date_missing_source_flagged':int(df['delivery_date_missing_flag'].sum()),
        'delivery_date_before_transaction_flagged':int(df['delivery_date_before_transaction_flag'].sum()),
        'return_reason_without_return_flagged':int(df['return_reason_without_return_flag'].sum()),
        'return_date_without_return_flagged':int(df['return_date_without_return_flag'].sum()),
        'unparsed_transaction_dates':int(df.transaction_date.isna().sum()),
        'missing_delivery_dates_after_cleaning':int(df.delivery_date.isna().sum()),
    }

    # Statistical tests. Interpret p-values with the very large sample size in mind.
    cont=pd.crosstab(df.buyer_state,df.return_flag)
    chi_state=chi2_contingency(cont)
    cont_category=pd.crosstab(df.product_category.astype('string'),df.return_flag)
    chi_category=chi2_contingency(cont_category)
    cont_pay=pd.crosstab(known.payment_mode.astype('string'),known.return_flag)
    chi_payment=chi2_contingency(cont_pay)
    metrics.update({
        'seller_rating_return_point_biserial_r':float(seller_corr.statistic),
        'seller_rating_return_p_value':float(seller_corr.pvalue),
        'state_return_chi2':float(chi_state.statistic),'state_return_p_value':float(chi_state.pvalue),
        'category_return_chi2':float(chi_category.statistic),'category_return_p_value':float(chi_category.pvalue),
        'payment_return_chi2':float(chi_payment.statistic),'payment_return_p_value':float(chi_payment.pvalue),
        'delivery_days_customer_rating_r':float(delivery_rating_corr.statistic) if delivery_rating_corr else None,
        'delivery_days_customer_rating_p_value':float(delivery_rating_corr.pvalue) if delivery_rating_corr else None,
        'monsoon_vs_non_monsoon_mannwhitney_p':float(monsoon_test.pvalue) if monsoon_test else None,
        'monsoon_avg_delivery_days':float(monsoon_on.mean()),'non_monsoon_avg_delivery_days':float(non_monsoon.mean()),
        'return_day_stats':return_day_stats,
        'annual_cod_transactions':annual_cod,
        '20pct_cod_shift_transactions_per_year':cod_20pct,
        'estimated_annual_cod_cost_savings_low_inr':cod_savings_low,
        'estimated_annual_cod_cost_savings_high_inr':cod_savings_high,
        'refund_value_at_risk_for_returns':refunds,
        'illustrative_10pct_reduction_refund_savings_inr':refunds*.10,
        'top_return_category':str(ret_cat.iloc[0].product_category),
        'top_category_refund_value':float(ret_cat.iloc[0].refund_value),
        'illustrative_top_category_10pct_refund_savings_inr':float(ret_cat.iloc[0].refund_value)*.10,
        'bottom_5_state_revenue':float(region.tail(5).revenue.sum()),
        'illustrative_5pct_uplift_bottom_5_state_revenue_inr':float(region.tail(5).revenue.sum()*.05),
        'anomalies_after_cleaning':anomaly,
    })

    # Save key analytical tables.
    table_map={
        'return_by_category.csv':ret_cat,'return_reasons_by_category.csv':ret_reason,
        'return_by_state.csv':ret_state,'return_by_seller_rating_band.csv':ret_by_rating,
        'delivery_by_state.csv':del_state,'delivery_by_category.csv':del_cat,'delivery_cross_state.csv':cross,
        'delivery_monsoon_comparison.csv':monthly,'payment_distribution.csv':payment_all,
        'payment_by_mode.csv':payment_known,'payment_by_state_share.csv':payment_state.reset_index(),
        'payment_by_segment_share.csv':payment_segment.reset_index(),'payment_by_device_share.csv':payment_device.reset_index(),
        'regional_performance.csv':region,'category_performance.csv':category,'customer_clv_by_segment.csv':seg_clv,
        'customer_segment_metrics.csv':seg_txn,'loyalty_metrics.csv':loyalty,'device_by_segment.csv':device,
        'monthly_revenue.csv':monthly_rev,'yearly_performance.csv':yearly,'seasonality_by_month.csv':month_season,
        'weekday_weekend.csv':weekday,'yearly_return_rate.csv':yearly_return,
    }
    for name,tab in table_map.items(): save_csv(tab, tables/name)
    with open(output/'metrics.json','w',encoding='utf-8') as f: json.dump(metrics,f,indent=2,default=lambda x: float(x) if isinstance(x,np.floating) else x)

    # Charts (13 focused exports, suitable for notebook and EDA PDF).
    chart_bar(ret_cat.set_index('product_category').return_rate*100,'Return rate by product category','Return rate (%)',charts/'return_analysis/01_return_rate_by_category.png',horizontal=True,fmt=lambda x:f'{x:.1f}%')
    top_reasons=ret_reason.groupby('return_reason').returns.sum().sort_values(ascending=False)
    chart_bar(top_reasons,'Return reasons across returned transactions','Return count',charts/'return_analysis/02_return_reasons.png',horizontal=True,fmt=lambda x:f'{x:,.0f}')
    chart_bar(ret_state.set_index('buyer_state').return_rate*100,'Return rate by buyer state','Return rate (%)',charts/'return_analysis/03_return_rate_by_state.png',horizontal=True,fmt=lambda x:f'{x:.1f}%')
    chart_bar(del_state.set_index('buyer_state').avg_delivery_days,'Average delivery days by buyer state','Average days',charts/'delivery_analysis/04_delivery_days_by_state.png',horizontal=True,fmt=lambda x:f'{x:.1f}')
    chart_bar(payment_all.set_index('payment_mode').transactions,'Payment mode mix (Unknown shown separately)','Transactions',charts/'payment_analysis/05_payment_mode_mix.png',horizontal=True,fmt=lambda x:f'{x:,.0f}')
    chart_bar(region.head(10).set_index('buyer_state').revenue/1e6,'Top states by revenue incl. GST','Revenue (₹ million)',charts/'regional_analysis/06_revenue_by_state.png',horizontal=True,fmt=lambda x:f'₹{x:.1f}M')
    chart_bar(category.set_index('product_category').revenue/1e6,'Revenue by product category','Revenue (₹ million)',charts/'category_analysis/07_revenue_by_category.png',horizontal=True,fmt=lambda x:f'₹{x:.1f}M')
    chart_bar(seg_clv.set_index('segment').avg_clv,'Average customer lifetime value by segment','Average 3-year revenue per customer (₹)',charts/'customer_analysis/08_clv_by_segment.png',horizontal=True,fmt=lambda x:f'₹{x:,.0f}')
    fig,ax=plt.subplots(figsize=(11,4.8)); ax.plot(pd.to_datetime(monthly_rev.month),monthly_rev.revenue/1e6,marker='o',linewidth=1.8)
    ax.set_title('Monthly revenue trend (2022-2024)',weight='bold'); ax.set_ylabel('Revenue (₹ million)'); ax.grid(alpha=.25); ax.spines[['top','right']].set_visible(False); fig.tight_layout(); fig.savefig(charts/'time_series/09_monthly_revenue.png',dpi=160); plt.close(fig)
    chart_bar(yearly.set_index('year').revenue/1e6,'Annual revenue incl. GST','Revenue (₹ million)',charts/'time_series/10_yearly_revenue.png',fmt=lambda x:f'₹{x:.1f}M')
    chart_bar(month_season.set_index('month_name')['mean'],'Average monthly revenue per transaction','Average revenue (₹)',charts/'time_series/11_average_revenue_by_month.png',fmt=lambda x:f'₹{x:,.0f}')
    chart_bar(weekday.set_index('day_type').aov,'Average order value: weekday vs weekend','Average revenue (₹)',charts/'time_series/12_weekday_weekend_aov.png',fmt=lambda x:f'₹{x:,.0f}')
    sample_idx=df.sample(min(100000,n),random_state=42).index
    fig,ax=plt.subplots(figsize=(9,5)); ax.scatter(df.loc[sample_idx,'seller_rating'],df.loc[sample_idx,'return_flag'],s=6,alpha=.12)
    ax.set_title('Seller rating vs return indicator (sampled points)',weight='bold'); ax.set_xlabel('Seller rating'); ax.set_ylabel('Return flag (0/1)'); ax.grid(alpha=.2); fig.tight_layout(); fig.savefig(charts/'return_analysis/13_seller_rating_return_scatter.png',dpi=160); plt.close(fig)

    # One-page recommendation register with assumptions explicit.
    top_cat=ret_cat.iloc[0].to_dict(); top_state=region.iloc[0].to_dict(); low_states=region.tail(5).buyer_state.tolist()
    top_cat_reasons=ret_reason.loc[ret_reason.product_category.eq(top_cat['product_category'])].sort_values('returns',ascending=False).return_reason.head(3).tolist()
    recommendations=[
      {'priority':1,'recommendation':f"Prioritize return prevention in {top_cat['product_category']}",
       'evidence':f"Highest observed category return rate: {top_cat['return_rate']:.1%}; top recorded reasons in this category: {', '.join(top_cat_reasons)}.",
       'action':'Run SKU/seller-level defect audits, tighten product content and packaging checks, then monitor category return rate weekly.',
       'illustrative_inr_impact':float(top_cat['refund_value'])*.10,'impact_label':f"Potential avoided {top_cat['product_category']} refund value if that category's recorded refunds fall 10% (scenario, not forecast)."},
      {'priority':2,'recommendation':'Shift a controlled share of COD orders to UPI',
       'evidence':f"COD accounts for {cod_n:,} transactions over the three-year dataset.",
       'action':'Pilot UPI incentives at checkout for repeat customers and high-COD states; track conversion, cancellation and return guardrails.',
       'illustrative_inr_impact_low':cod_savings_low,'illustrative_inr_impact_high':cod_savings_high,
       'impact_label':f"Annual handling-cost savings scenario for shifting 20% of average annual COD volume at ₹50-₹100 per shifted order."},
      {'priority':3,'recommendation':f"Launch a delivery improvement plan for slower states and inter-state lanes",
       'evidence':f"Best revenue state is {top_state['buyer_state']}; lowest-five revenue states are {', '.join(low_states)}. Cross-state delivery averages {float(cross.loc[cross.cross_state_order.eq(1),'mean'].iloc[0]) if (cross.cross_state_order==1).any() else float('nan'):.1f} days.",
       'action':'Set explicit promised-delivery SLAs by lane, segment carrier performance, and instrument exception reasons before claiming on-time delivery.',
       'illustrative_inr_impact':float(region.tail(5).revenue.sum()*.05),'impact_label':'Illustrative 5% revenue-uplift scenario across the five lowest-revenue states; requires demand and margin validation.'},
    ]
    with open(output/'recommendations.json','w',encoding='utf-8') as f: json.dump(recommendations,f,indent=2,default=str)

    print(json.dumps({'rows':n,'charts':len(list(charts.rglob('*.png'))),'metrics':metrics},indent=2,default=str))
    return metrics


def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--cleaned',default='data/processed/ecommerce-transactions-cleaned.csv'); ap.add_argument('--profile',default='data/processed/cleaning_profile.json'); ap.add_argument('--outdir',default='.'); args=ap.parse_args()
    run_eda(args.cleaned,args.profile,args.outdir)
if __name__=='__main__': main()
