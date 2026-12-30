"""指数官方价格序列；只按返回的正式名称匹配ETF披露的标的。"""
import json
from concurrent.futures import ThreadPoolExecutor
from build_universe import cached,ROOT

CATALOG={
 'H30184':('行业','电子'),'399967':('行业','国防军工'),'399986':('行业','银行'),
 '399975':('行业','非银金融'),'399989':('行业','医药生物'),'399997':('行业','食品饮料'),
 '399976':('主题','新能源汽车'),'931079':('主题','5G通信'),'931087':('主题','科技龙头'),
 '000819':('行业','有色金属'),'000991':('行业','医药生物'),
 '000928':('行业','煤炭/石油石化'),'000929':('主题','原材料'),'000930':('主题','工业'),
 '000931':('主题','可选消费'),'000932':('主题','主要消费'),'000933':('行业','医药生物'),
 '000934':('主题','金融'),'000935':('主题','信息技术'),'000936':('行业','通信'),
 '000937':('行业','公用事业')}
def one(item):
    code,category=item
    url=f'https://www.csindex.com.cn/csindex-home/perf/index-perf?indexCode={code}&startDate=20251211&endDate=20261218'
    try:
        result=cached('index-'+code,url,'https://www.csindex.com.cn/')
        rows=result.get('data',[])
        if not rows:raise ValueError('无官方行情')
        return {'code':code,'name':rows[-1]['indexNameCnAll'],'category':category[0],'sector':category[1],'source':url,'points':rows,'classification_status':'model_reviewed_current_name','historical_effective_dates':'pending'}
    except Exception as e:return {'code':code,'error':str(e)}
def main():
    with ThreadPoolExecutor(max_workers=3) as pool:results=list(pool.map(one,CATALOG.items()))
    (ROOT/'index-catalog.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps([{'code':r['code'],'name':r.get('name'),'error':r.get('error')} for r in results],ensure_ascii=True),flush=True)
if __name__=='__main__':main()
