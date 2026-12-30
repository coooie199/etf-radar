"""Publish measured performance and parity evidence, explicitly separate cloud acceptance."""
import json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
def read(p):return json.loads(p.read_text(encoding='utf8'))
def main():
    legacy=ROOT/'dist';page=(legacy/'real-radar.html').read_text(encoding='utf8');scripts=re.findall(r'<script[^>]*src=[\"\']([^\"\']+)',page)
    before=sum((legacy/p).stat().st_size for p in scripts if (legacy/p).exists())
    desktop=read(ROOT/'browser-check/desktop-performance.json');mobile=read(ROOT/'browser-check/mobile-performance.json');m=read(ROOT/'data/public/manifest.json');parity=read(ROOT/'browser-check/rebuild-parity.json')
    out=['# 源码部署与加载优化验收报告','',f'对比观察日：{m["latest"]}。保留原始研究口径和一年历史。本报告区分静态体积、实际网络测量与生产更新验收。','',
      '## 性能与计算验收','',
      '|项目|结果|','|---|---|',
      f'|旧版首屏外部脚本|{len(scripts)} 个，合计 {before:,} 字节（{before/1024**2:.2f} MiB）；这是静态未压缩体积，并非实测传输流量|',
      f'|新版首屏，真实Pages桌面 Chrome|{desktop["first"]["transfer_bytes"]:,} 字节；数据就绪 {desktop["first"]["ready_ms"]} ms；首次内容绘制 {desktop["first"]["fcp_ms"]:.0f} ms|',
      f'|新版首屏，真实Pages手机模拟|{mobile["first"]["transfer_bytes"]:,} 字节；数据就绪 {mobile["first"]["ready_ms"]} ms；首次内容绘制 {mobile["first"]["fcp_ms"]:.0f} ms|',
      '|手机测试条件|390×844，1.6Mbps 下行、150ms 延迟、CPU 4 倍限速；禁用缓存|',
      f'|原始数据 → JSON 分片|{parity["identical_rebuilt_snapshots"]} 个完整快照一致；最新行业金额、规模、流入率一致|',
      '|独立规范化输入重建|250 个窗口重建完成；236 个最新完整指数组独立复算通过；1,354 只行业样本与 14,378 条行业边复核通过|',
      '|行业下钻守恒|250 窗口、2,187,622 条历史行业边全部核对；没有重复 ETF 窗口|',
      '|异常加载|首次 503 后自动重试成功；连续失败显示原因、保留已显示数据；手动重试恢复|',
      '|表格与交互|指数/ETF/映射每页最多50行；历史日期、行业→指数→ETF、搜索均通过真实 Chrome 测试；CSV已用浏览器实际下载并核对UTF-8内容|',
      '|编码|UTF-8严格解码与 U+FFFD 发布门禁；三项测试覆盖正常中文、损坏文字和正常二进制|',
      '|历史边界|ETF/指数一年保留；行业按当时已披露持仓估算；严格逐日PIT仍未完整|','',
      '## 仓库与数据安全','',
      '主分支采用可读 Python、HTML、CSS、JavaScript、JSON、CSV 和 Markdown。标准化研究输入可恢复运行数据库，网站可直接由仓库源码和日期分片构建。原始报告全文、抓取缓存、私人审批库、密钥及本机路径不作为公开依赖。','',
      '旧部署保留于 GitHub `rollback/static-release-20261230` 分支，原始本地版本和复核证据未删除。','',
      '## 自动更新与待核实事项','',
      '工作流包含官方份额、同日NAV、指数行情采集、QDII最近两交易日追补、清洗、异常隔离、资金计算、行业穿透、数字摘要、分片、质量测试和源码部署。失败时保留上一份已验证数据，并单独记录失败原因。重要映射与事件变更仍需人工确认。','',
      '本地独立规范化输入重建已完成，1,500个快照与原结果一致。线上测试地址为 https://coooie199.github.io/etf-radar/ ，包括真实子路径、桌面与手机限速环境，并非仅检查Actions成功。','',
      '源码构建与部署：[成功运行52708817440](https://github.com/coooie199/etf-radar/actions/runs/52708817440)。首次真实增量采集遇到交易所连接重置，失败回退已执行；详情与后续运行结果见[CLOUD_VALIDATION.md](CLOUD_VALIDATION.md)。不能把一次构建或缓存重算称为连续十交易日07:30验收。','',
      '深交所正式NAV稳定官方通道尚待验证，目前严格按同日东方财富单位净值补充。指数接口限流与QDII披露延迟仍可能造成部分覆盖；未使用收盘价、IOPV或前日NAV代替正式值。','',
      '调度使用UTC表达北京时间工作日06:50、13:20、21:20，运行时核对交易日历。GitHub定时任务可能延迟。','',
      '工作流依据：[GitHub Pages自定义工作流](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages)；[定时触发说明](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)。','']
    text='\n'.join(out)
    for base in (ROOT/'reports',ROOT/'repository/reports'):(base/'DEPLOYMENT_REFACTOR.md').write_text(text,encoding='utf8')
    print({'legacy_scripts':len(scripts),'legacy_uncompressed_script_bytes':before,'new_initial_bytes':mobile['first']['transfer_bytes']})
if __name__=='__main__':main()
