import re
from exchange_probe import read,OUT
s=(OUT/'csi-app.js').read_text(encoding='utf8')
h=re.search(r'"chunk-5acbcd51":"([a-f0-9]+)"',s).group(1)
t=read('https://www.csindex.com.cn/static/js/chunk-5acbcd51.'+h+'.js','https://www.csindex.com.cn/')
(OUT/'csi-list.js').write_text(t,encoding='utf8')
print('\n'.join(t[max(0,m.start()-300):m.start()+400] for m in re.finditer('searchInput|pageSize|pageNum',t))[:12000])
