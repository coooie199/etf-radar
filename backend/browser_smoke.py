"""真实 Chrome 页面加载检查；输出保存在项目目录。"""
import subprocess
from pathlib import Path

root=Path(__file__).resolve().parent.parent
output=root/'browser-check'
output.mkdir(exist_ok=True)
command=[r'C:\Program Files\Google\Chrome\Application\chrome.exe','--headless','--disable-gpu','--no-first-run',
         '--user-data-dir='+str(output/'profile'),'--virtual-time-budget=3000','--dump-dom',(root/'index.html').as_uri()]
try:
    result=subprocess.run(command,capture_output=True,timeout=25)
    (output/'page.html').write_bytes(result.stdout)
    (output/'stderr.txt').write_bytes(result.stderr)
    html=result.stdout.decode('utf8',errors='replace')
    success='第三方历史份额' in html and '<polyline' in html and '2026-12-18' in html
    print('Browser render check:',success,'exit:',result.returncode)
    if not success:raise SystemExit(1)
except subprocess.TimeoutExpired:
    print('Chrome did not complete within 25 seconds.')
    raise SystemExit(1)
