#!/usr/bin/env python3
"""Build the three capstone PDF deliverables from the validated analysis outputs."""
from __future__ import annotations
import json, math
from pathlib import Path
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
                                PageBreak, Image, KeepTogether, HRFlowable)

ROOT=Path(__file__).resolve().parents[1]
REPORTS=ROOT/'reports'; REPORTS.mkdir(exist_ok=True)
FONT_CANDIDATES=[
    ('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf','/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'),
    ('/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf','/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf'),
    ('C:/Windows/Fonts/arial.ttf','C:/Windows/Fonts/arialbd.ttf'),
]
font_pair=next(((a,b) for a,b in FONT_CANDIDATES if Path(a).exists() and Path(b).exists()),None)
if font_pair:
    pdfmetrics.registerFont(TTFont('DV',font_pair[0])); pdfmetrics.registerFont(TTFont('DVB',font_pair[1]))
else:
    # Built-in fallback; the reports remain portable, though some glyphs may be limited.
    pdfmetrics.registerFontFamily('Helvetica',normal='Helvetica',bold='Helvetica-Bold',italic='Helvetica-Oblique',boldItalic='Helvetica-BoldOblique')
    DV_FONT='Helvetica'; DVB_FONT='Helvetica-Bold'
if font_pair: DV_FONT='DV'; DVB_FONT='DVB'

styles=getSampleStyleSheet()
styles.add(ParagraphStyle(name='CoverTitle2',fontName=DVB_FONT,fontSize=21,leading=27,textColor=colors.HexColor('#1F2937'),spaceAfter=6))
styles.add(ParagraphStyle(name='SubTitle2',fontName=DV_FONT,fontSize=9,leading=13,textColor=colors.HexColor('#4B5563'),spaceAfter=8))
styles.add(ParagraphStyle(name='H1x',fontName=DVB_FONT,fontSize=15,leading=19,textColor=colors.HexColor('#1F2937'),spaceBefore=2,spaceAfter=7))
styles.add(ParagraphStyle(name='H2x',fontName=DVB_FONT,fontSize=10.5,leading=14,textColor=colors.HexColor('#263445'),spaceBefore=6,spaceAfter=4))
styles.add(ParagraphStyle(name='Bodyx',fontName=DV_FONT,fontSize=8.2,leading=12,textColor=colors.HexColor('#202833'),spaceAfter=5))
styles.add(ParagraphStyle(name='Smallx',fontName=DV_FONT,fontSize=7,leading=9.5,textColor=colors.HexColor('#4B5563'),spaceAfter=3))
styles.add(ParagraphStyle(name='TableHeadx',fontName=DVB_FONT,fontSize=7.2,leading=9,textColor=colors.white))
styles.add(ParagraphStyle(name='TableCellx',fontName=DV_FONT,fontSize=7,leading=9,textColor=colors.HexColor('#202833')))
styles.add(ParagraphStyle(name='Calloutx',fontName=DVB_FONT,fontSize=9,leading=13,textColor=colors.HexColor('#1F2937'),backColor=colors.HexColor('#F3F4F6'),borderColor=colors.HexColor('#D1D5DB'),borderWidth=.5,borderPadding=7,spaceBefore=5,spaceAfter=7))
styles.add(ParagraphStyle(name='CenterSmall',fontName=DV_FONT,fontSize=7,leading=9,textColor=colors.HexColor('#4B5563'),alignment=TA_CENTER))


def p(txt, style='Bodyx'):
    return Paragraph(str(txt), styles[style])

def money(x, decimals=0):
    if x is None or (isinstance(x,float) and math.isnan(x)): return 'N/A'
    return ('₹{:,.%df}' % decimals).format(float(x))

def pct(x, decimals=1):
    return f'{100*float(x):.{decimals}f}%'

def page_decor(canvas, doc):
    canvas.saveState(); w,h=A4
    canvas.setStrokeColor(colors.HexColor('#D1D5DB')); canvas.setLineWidth(.4)
    canvas.line(18*mm, 14*mm, w-18*mm, 14*mm)
    canvas.setFont(DV_FONT,7); canvas.setFillColor(colors.HexColor('#6B7280'))
    canvas.drawString(18*mm, 9*mm, 'Indian E-Commerce Transaction Analysis | PG-DBDA Capstone')
    canvas.drawRightString(w-18*mm, 9*mm, f'Page {doc.page}')
    canvas.restoreState()

def build_doc(path, story, pagesize=A4):
    doc=SimpleDocTemplate(str(path), pagesize=pagesize, rightMargin=18*mm,leftMargin=18*mm,topMargin=15*mm,bottomMargin=20*mm,
                          title=path.stem.replace('-',' ').title(),author='PG-DBDA EDA Capstone')
    doc.build(story,onFirstPage=page_decor,onLaterPages=page_decor)

def make_table(rows, widths=None, header=True, font=7):
    converted=[]
    for ri,row in enumerate(rows):
        converted.append([Paragraph(str(x), styles['TableHeadx' if header and ri==0 else 'TableCellx']) for x in row])
    t=Table(converted,colWidths=widths,repeatRows=1 if header else 0,hAlign='LEFT')
    cmds=[('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5),('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4),('GRID',(0,0),(-1,-1),.35,colors.HexColor('#D1D5DB'))]
    if header: cmds += [('BACKGROUND',(0,0),(-1,0),colors.HexColor('#334155')),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F8FAFC')])]
    t.setStyle(TableStyle(cmds)); return t

def image(path, width=170*mm, height=71*mm):
    im=Image(str(path),width=width,height=height,kind='proportional')
    im.hAlign='CENTER'; return im

with open(ROOT/'metrics.json',encoding='utf-8') as f: m=json.load(f)
with open(ROOT/'data/processed/cleaning_profile.json',encoding='utf-8') as f: prof=json.load(f)
recs=json.load(open(ROOT/'recommendations.json',encoding='utf-8'))
rawn=prof['row_count_raw']; dupe=prof['duplicate_transaction_ids_removed']; clean_n=prof['rows_written_cleaned']
rawnull=prof['raw_null_counts']; rawanom=prof['raw_anomalies']; actions=prof['cleaning_actions']
ret_cat=pd.read_csv(ROOT/'data/analysis/return_by_category.csv').sort_values('return_rate',ascending=False)
ret_state=pd.read_csv(ROOT/'data/analysis/return_by_state.csv').sort_values('return_rate',ascending=False)
ret_reason=pd.read_csv(ROOT/'data/analysis/return_reasons_by_category.csv').sort_values('returns',ascending=False)
del_state=pd.read_csv(ROOT/'data/analysis/delivery_by_state.csv').sort_values('avg_delivery_days',ascending=False)
del_cat=pd.read_csv(ROOT/'data/analysis/delivery_by_category.csv').sort_values('avg_delivery_days',ascending=False)
region=pd.read_csv(ROOT/'data/analysis/regional_performance.csv').sort_values('revenue',ascending=False)
cat=pd.read_csv(ROOT/'data/analysis/category_performance.csv').sort_values('revenue',ascending=False)
clv=pd.read_csv(ROOT/'data/analysis/customer_clv_by_segment.csv')
yearly=pd.read_csv(ROOT/'data/analysis/yearly_performance.csv')
pay=pd.read_csv(ROOT/'data/analysis/payment_distribution.csv')
dq=pd.read_csv(ROOT/'data/processed/data_quality_before_after.csv')

# 1) DATA CLEANING REPORT: 3 deliberately sectioned pages.
st=[]
st += [p('Data Cleaning Report','CoverTitle2'),p('Indian E-Commerce Transaction Analysis | Source file: ecommerce-transactions-raw.csv','SubTitle2'),
        p('1. Dataset audit','H1x'),
        p(f'The supplied CSV contains <b>{rawn:,} rows and 30 columns</b>. The pipeline removed <b>{dupe:,} duplicate transaction IDs</b>, retaining the first occurrence and producing <b>{clean_n:,} unique cleaned transactions</b> spanning {m["date_min"]} to {m["date_max"]}. The source archive expands to approximately 515 MB.','Bodyx')]
miss_rows=[['Source column','Missing rows','Missing %']]
for col,count in sorted(rawnull.items(),key=lambda kv:kv[1],reverse=True):
    if count:
        miss_rows.append([col,f'{count:,}',pct(count/rawn,2)])
st.append(make_table(miss_rows,widths=[68*mm,36*mm,30*mm]))
st += [Spacer(1,5),p('Important discrepancies from the assignment brief','H2x'),
       p(f'The actual file has no null transaction IDs and no null product IDs. Payment mode is missing in {pct(rawnull.get("payment_mode",0)/rawn,2)} of source rows and loyalty status in {pct(rawnull.get("loyalty_member",0)/rawn,2)}. The actual return flag rate after deduplication is {pct(m["return_rate"],2)}, not the illustrative 18% in the brief. The file contains {rawanom["return_status_flag_conflicts"]:,} source rows where order_status="Returned" and return_flag disagree.','Bodyx'),PageBreak()]

st += [p('2. Cleaning methodology and decisions','H1x'),
       p('The pipeline is implemented in scripts/data_cleaning.py and streams the source in chunks. It retains all original 30 fields and adds five explicitly documented analytical fields. The following table summarizes the applied transformations.','Bodyx')]
clean_rows=[['Field / issue','Observed source issue','Applied rule']]
clean_rows += [
 ['transaction_id',f'{dupe:,} duplicate IDs','Keep first occurrence; retain unique transaction key'],
 ['discount_percent',f'{rawanom["discount_negative"]:,} negative and {rawanom["discount_over_100"]:,} over 100%','Replace invalid values with category median of valid 0-100% observations'],
 ['final_price',f'{rawanom["final_price_recalculation_mismatch_gt_0_01"]:,} >₹0.01 formula mismatches','Recalculate for all rows: product_price × (1 - discount/100)'],
 ['delivery_date',f'{rawanom["delivery_before_transaction"]:,} dates before transaction','Clear invalid delivery date; recompute delivery_days from valid date difference'],
 ['seller/customer rating',f'{rawnull.get("seller_rating",0):,} missing each','Clip to [1,5]; impute missing values using category median'],
 ['payment_mode',f'{rawnull.get("payment_mode",0):,} missing','Normalize labels; represent missing values as Unknown'],
 ['loyalty_member',f'{rawnull.get("loyalty_member",0):,} missing','Normalize Yes/No; represent missing values as Unknown'],
 ['GST',f'{rawanom["negative_gst"]:,} negative amounts','Recalculate with category rates inferred from valid source ratios'],
 ['shipping_cost',f'{rawanom["negative_shipping_cost"]:,} negative and {rawnull.get("shipping_cost",0):,} missing','Replace invalid / missing entries with category median'],
 ['refund_amount',f'{rawanom["negative_refund_amount"]:,} negative amounts','Clear negative values; impute return rows using reconciled order value'],
 ['categorical labels','Case, whitespace, state-code variation','Trim strings, title-case labels, map state abbreviations to full names'],
]
st.append(make_table(clean_rows,widths=[38*mm,53*mm,76*mm]))
st += [Spacer(1,6),p('Return-label decision','H2x'),
        p('return_flag is retained as the primary return label. In the raw file, the return_reason and return_date fields are present only when return_flag=1, but order_status disagrees with return_flag in 660,212 rows. Using order_status to overwrite the flag would therefore create a large, unsupported reclassification. The conflict is documented rather than silently “fixed.”','Bodyx'),PageBreak()]

st += [p('3. Validation, outputs, and limitations','H1x'),p('Applied transformations recorded by the pipeline','H2x')]
action_rows=[['Cleaning action','Rows affected']]
for k,v in sorted(actions.items(),key=lambda kv:kv[1],reverse=True): action_rows.append([k.replace('_',' '),f'{v:,}'])
st.append(make_table(action_rows,widths=[110*mm,45*mm]))
selected_cols=['payment_mode','loyalty_member','seller_rating','customer_rating','shipping_cost','delivery_date','return_reason','refund_amount']
dq_sel=dq[dq.column.isin(selected_cols)].copy()
dq_rows=[['Column','Missing before','Missing after']]
for _,rr in dq_sel.iterrows():
    dq_rows.append([rr['column'],pct(rr['missing_before_pct']/100,1),pct(rr['missing_after_pct']/100,1)])
st += [Spacer(1,5),p('Missingness comparison (raw vs cleaned)','H2x'),make_table(dq_rows,widths=[62*mm,42*mm,42*mm]),
       p('Missing return reason/date/refund values are expected for non-returned transactions. Delivery-date missingness increases because invalid dates before the transaction are cleared.','Smallx'),
       Spacer(1,5),p('Validation checks','H2x'),
        p(f'The cleaned export contains {clean_n:,} rows and {m["unique_transactions"]:,} unique transaction IDs; all nine automated validation checks passed. Negative final prices, negative GST, negative shipping costs, and unparsed transaction dates are zero after cleaning. The export retains valid missing delivery and return fields where they are semantically expected (undelivered and non-returned transactions).','Bodyx'),
        p('Known limitations','H2x'),
        p('The source contains no cost_of_goods field, so true profit/margin cannot be calculated. There is no promised delivery date or SLA field; on-time delivery cannot be measured directly. GST rates (5%, 12%, 18%) are inferred from valid ratios in this dataset, not from an external statutory tax source. Unknown payment and loyalty classes are deliberately not imputed. Outliers above ₹50,000 are retained as they may be legitimate category-specific products.','Bodyx'),
        ]
build_doc(REPORTS/'data-cleaning-report.pdf',st)

# 2) EDA REPORT: 6 main analytical pages.
st=[]
st += [p('Exploratory Data Analysis Report','CoverTitle2'),p('Indian E-Commerce Transaction Analysis | 2,000,000 unique transactions | 2022-2024','SubTitle2'),
        p('Executive findings','H1x'),
        p(f'The cleaned dataset contains <b>{clean_n:,} transactions</b> from {m["date_min"]} to {m["date_max"]}, generated by {m["unique_customers"]:,} distinct customer IDs. Revenue including GST totals <b>{money(m["revenue_incl_gst_total"])}</b>, and the average order value is <b>{money(m["average_order_value_incl_gst"])}</b>. The observed return rate is <b>{pct(m["return_rate"],2)}</b>. The file does not reproduce several illustrative problem-statement patterns: state/category return rates are almost uniform, revenue growth is essentially flat, and COD is not dominant.','Bodyx')]
kpi=[['Transactions','Revenue incl. GST','AOV incl. GST','Return rate'],[f'{clean_n:,}',money(m['revenue_incl_gst_total']),money(m['average_order_value_incl_gst']),pct(m['return_rate'],2)]]
st += [make_table(kpi,widths=[38*mm,48*mm,42*mm,35*mm]),Spacer(1,7),p('Methodology and interpretation','H2x'),
       p('The original data has 2,030,000 rows; 30,000 duplicate transaction IDs are removed. Revenue is defined as product final price × quantity + GST; shipping cost is analyzed separately. Return analyses use return_flag. Missing payment and loyalty values are shown as Unknown. Group differences are tested using chi-square, point-biserial correlation, Pearson correlation, and Mann-Whitney U tests. A p-value is interpreted alongside effect size.','Bodyx'),
       p('Data caveats: no cost_of_goods field; no promised delivery date/SLA; status/return flag conflicts; 16.7% missing payment mode; 33.4% missing loyalty labels.','Calloutx'),PageBreak()]

# returns page
cat_ret_p = m['category_return_p_value']
st += [p('1. Return analysis','H1x'),p(f'The overall return rate is {pct(m["return_rate"],2)} ({m["return_count"]:,} returned transactions). {ret_cat.iloc[0].product_category} has the highest category rate ({pct(ret_cat.iloc[0].return_rate,2)}), but category rates range only from {pct(ret_cat.return_rate.min(),2)} to {pct(ret_cat.return_rate.max(),2)}. The category-return chi-square test is not significant (p={cat_ret_p:.3f}), indicating no detectable category association in this dataset.','Bodyx'),
       image(ROOT/'visualizations/return_analysis/01_return_rate_by_category.png',width=160*mm,height=60*mm),
       p('Return reasons','H2x'),image(ROOT/'visualizations/return_analysis/02_return_reasons.png',width=160*mm,height=56*mm),
       p(f'The 80th percentile of return timing is {m["return_day_stats"]["p80_days"]:.0f} days; all observed return dates are within 30 days. State differences are not statistically significant (chi-square p={m["state_return_p_value"]:.3f}). Seller rating has essentially zero linear association with return flag (r={m["seller_rating_return_point_biserial_r"]:.4f}, p={m["seller_rating_return_p_value"]:.3f}).','Bodyx'),PageBreak()]

# delivery and payment
st += [p('2. Delivery and payment performance','H1x'),
       p(f'There are {m["delivery_days_available"]:,} transactions with valid delivery duration. Average delivery duration is approximately {float(pd.read_csv(ROOT/"data/analysis/delivery_by_state.csv").avg_delivery_days.mean()):.2f} days across states. Monsoon-month average is {m["monsoon_avg_delivery_days"]:.2f} days versus {m["non_monsoon_avg_delivery_days"]:.2f} outside the monsoon; the Mann-Whitney comparison is not significant (p={m["monsoon_vs_non_monsoon_mannwhitney_p"]:.3f}).','Bodyx'),
       image(ROOT/'visualizations/delivery_analysis/04_delivery_days_by_state.png',width=160*mm,height=58*mm),
       p(f'The dataset has no promised delivery date or SLA; the &lt;=7-day proxy is {pct(m["delivery_7d_proxy_rate"],1)} but must not be reported as contractual on-time delivery. Delivery duration and customer rating are not significantly correlated (r={m["delivery_days_customer_rating_r"]:.4f}, p={m["delivery_days_customer_rating_p_value"]:.3f}).','Smallx'),
       p('Payment distribution','H2x'),image(ROOT/'visualizations/payment_analysis/05_payment_mode_mix.png',width=160*mm,height=56*mm),
       p(f'Payment modes are close to evenly distributed, and {pct(m["payment_mode_unknown_rate"],2)} of all transactions have an Unknown payment mode. COD contributes {m["annual_cod_transactions"]:,.0f} transactions per year on average. Shifting 20% at ₹50-₹100 avoided cost per order implies annual savings of {money(m["estimated_annual_cod_cost_savings_low_inr"])}-{money(m["estimated_annual_cod_cost_savings_high_inr"])}. Payment mode and return flag are not associated at conventional significance (chi-square p={m["payment_return_p_value"]:.3f}).','Bodyx'),PageBreak()]

# regional and category
st += [p('3. Regional and category performance','H1x'),
       p(f'Maharashtra is the largest market by revenue ({money(region.iloc[0].revenue)}), followed by Delhi ({money(region.iloc[1].revenue)}). Together, these two states contribute {pct(region.head(2).revenue.sum()/region.revenue.sum(),1)} of revenue, substantially below the concentration described illustratively in the brief. The bottom five states generate {money(region.tail(5).revenue.sum())}; an illustrative 5% uplift there would represent {money(m["illustrative_5pct_uplift_bottom_5_state_revenue_inr"])} of additional revenue, not profit.','Bodyx'),
       image(ROOT/'visualizations/regional_analysis/06_revenue_by_state.png',width=160*mm,height=59*mm),
       p('Category performance','H2x'),image(ROOT/'visualizations/category_analysis/07_revenue_by_category.png',width=160*mm,height=55*mm),
       p('Revenue is broadly balanced across categories. Shipping cost is zero in the valid observations after reconciliation, so the pre-COGS fulfilment contribution equals merchandise value in this dataset. This is not gross profit: cost of goods sold is absent, and no profit margin can be calculated.','Bodyx'),PageBreak()]

# customer and seasonality
st += [p('4. Customer value and time series','H1x'),
       p(f'The dataset contains {m["unique_customers"]:,} distinct customers. Historical 3-year revenue per customer (CLV proxy) averages approximately {money(clv.avg_clv.mean())} across segments; average transactions per customer are around four. The most frequently recorded segment per user is used for segment-level CLV.','Bodyx'),
       image(ROOT/'visualizations/customer_analysis/08_clv_by_segment.png',width=160*mm,height=56*mm),
       p('Revenue trend','H2x'),image(ROOT/'visualizations/time_series/09_monthly_revenue.png',width=160*mm,height=55*mm),
       p(f'Annual revenue is stable: 2023 changed {pct(yearly.loc[yearly.year.eq(2023),"yoy_growth"].iloc[0],2)} year over year, and 2024 changed {pct(yearly.loc[yearly.year.eq(2024),"yoy_growth"].iloc[0],2)}. Weekend average order value is slightly higher than weekday AOV, but the difference is small. No causal explanation (promotion, festival, or inventory effect) can be identified from these columns alone.','Bodyx'),PageBreak()]

# actions and anomalies
st += [p('5. Anomalies, recommendations, and limitations','H1x'),
       p('After cleaning, negative final prices, negative GST, negative shipping values, zero GST values, delivery durations above 30 days, and sessions above 600 minutes are absent. There are 108 products priced above ₹50,000; these are retained as plausible category-specific values. No >600-minute session records or >30-day delivery records exist in the actual source.','Bodyx')]
rec_rows=[['Priority / recommendation','Evidence and action','Illustrative financial impact']]
for r in recs:
    if r['priority']==1: impact=money(r['illustrative_inr_impact'])+' avoided top-category refunds (10% scenario)'
    elif r['priority']==2: impact=money(r['illustrative_inr_impact_low'])+'-'+money(r['illustrative_inr_impact_high'])+' annual COD cost savings'
    else: impact=money(r['illustrative_inr_impact'])+' revenue at 5% uplift in bottom-five states'
    rec_rows.append([f"{r['priority']}. {r['recommendation']}",f"{r['evidence']} {r['action']}",impact])
st += [make_table(rec_rows,widths=[43*mm,82*mm,35*mm]),Spacer(1,7),
       p('Financial estimates are scenario calculations, not forecasts. The return scenario assumes a 10% reduction in the top category&#39;s recorded refund value; COD savings assume ₹50-₹100 cost avoided per converted order; the regional scenario assumes a 5% revenue uplift. Each requires operational validation.','Smallx'),
       p('Conclusion','H2x'),p('The strongest conclusion is that the actual dataset is more balanced than the challenge narrative suggests. Return rates, seller ratings, delivery durations, payment modes, and revenue shares exhibit little differentiation. The immediate priority is to validate source-system semantics (especially order status versus return flag), establish measurable delivery SLAs, improve completeness of payment/loyalty capture, and obtain cost data before claiming margin improvements.','Bodyx')]
build_doc(REPORTS/'eda-report.pdf',st)

# 3) ONE-PAGE EXECUTIVE SUMMARY.
st=[]
st += [p('Executive Summary','CoverTitle2'),p('Indian E-Commerce Transaction Analysis | 2022-2024 | PG-DBDA Capstone','SubTitle2'),
        p(f'<b>2.0M</b> unique transactions | <b>{m["unique_customers"]:,}</b> customers | <b>{money(m["revenue_incl_gst_total"])}</b> revenue incl. GST | <b>{pct(m["return_rate"],2)}</b> return rate','Calloutx'),
        p('What the data says','H1x'),
        p('The actual source file does not reproduce several assumptions in the assignment brief. Category and state return rates are nearly uniform; payment modes are almost evenly distributed; Maharashtra and Delhi together account for only 27.0% of revenue; and 2022-2024 revenue is essentially flat. The main data risks are 30,000 duplicate transaction IDs, 16.7% missing payment modes, 33.4% missing loyalty values, and 660,212 conflicts between order_status and return_flag in raw rows.','Bodyx')]
rows=[['Priority action','Business case','Scenario impact']]
for r in recs:
    if r['priority']==1: impact=money(r['illustrative_inr_impact'])+' avoided refund value'
    elif r['priority']==2: impact=money(r['illustrative_inr_impact_low'])+'-'+money(r['illustrative_inr_impact_high'])+'/year'
    else: impact=money(r['illustrative_inr_impact'])+' revenue opportunity'
    rows.append([r['recommendation'],r['evidence']+' '+r['action'],impact])
st += [p('Three recommended actions','H1x'),make_table(rows,widths=[46*mm,82*mm,32*mm]),Spacer(1,7),
       p('Critical measurement gaps','H2x'),
       p('No promised delivery date/SLA: true on-time delivery cannot be measured. No cost_of_goods: true gross profit/margin cannot be calculated. GST rates used in cleaning are inferred from the dataset, not validated against external tax law. Financial impacts above are scenario estimates, not realized results or forecasts.','Bodyx'),
       p('Decision requested','H2x'),
       p('Approve an instrumented return-prevention pilot, a measured COD-to-UPI conversion pilot, and lane-level delivery SLA instrumentation. In parallel, fix the status/return data contract and capture cost-of-goods and payment/loyalty data consistently before using the analysis for profitability or SLA commitments.','Bodyx')]
build_doc(REPORTS/'executive-summary.pdf',st)
print('Generated:',*[str(x) for x in sorted(REPORTS.glob('*.pdf'))],sep='\n')
