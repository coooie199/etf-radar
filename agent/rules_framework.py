"""Free deterministic report structure. These are project rules, not causal proof."""
from decimal import Decimal as D

def interpret(row):
    amount=row['five_day_flow_cny'];price=row['five_day_return_pct'];driver=row['drivers']['five_day']
    if amount is None or price is None:relation='价流关系缺少输入'
    elif D(amount)==0:relation='五日净额为零'
    elif D(price)==0:relation='五日价格持平'
    elif D(price)>0:relation='上涨、流入（趋势确认）' if D(amount)>0 else '上涨、流出（获利了结）'
    else:relation='下跌、流入（逆势加仓）' if D(amount)>0 else '下跌、流出（趋势瓦解）'
    positive=D(driver['gross_in_cny']);negative=D(driver['gross_out_cny']);gross=positive-negative
    offset=(gross-abs(positive+negative))/gross*100 if gross else None
    return {'price_flow_relation':relation,'offset_pct':str(offset) if offset is not None else None,
        'top3_abs_contribution_pct':driver['top3_abs_contribution_pct'],
        'explanation':'价流标签描述本窗口的价格与申赎关系。正负贡献及主要ETF解释金额的构成，不能证明买入动机或后续走势。'}

def report_sections(facts):
    rows=[]
    for r in facts['sectors']:
        analysis=interpret(r);concentration=analysis['top3_abs_contribution_pct']
        rows.append({'sector':r['sector'],**analysis,'text':r['sector']+'：'+analysis['price_flow_relation']+
            ('，前三ETF占贡献绝对值 '+f'{D(concentration):.2f}%' if concentration is not None else '，没有非零贡献')})
    return {'version':'rules-v1','kind':'deterministic_explanatory_framework','paid_model_calls':0,
        'sections':['观察窗口与覆盖','当日及五日资金事实','ETF贡献与对冲','价格与申赎关系','背景证据状态','缺失与解释边界'],
        'sector_interpretations':rows,
        'note':'这是本项目固定分析框架。脚本可解释资金计算构成，宏观原因仍需外部证据；不调用模型。'}
