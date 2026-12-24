import sys,base64
from playwright.sync_api import sync_playwright
L,ex,size=sys.argv[1],sys.argv[2],int(sys.argv[3]);jobs=sys.argv[4:]
with sync_playwright() as p:
    b=p.chromium.launch(executable_path=ex,args=['--use-angle=metal','--enable-gpu','--ignore-gpu-blocklist'])
    g=b.new_page();g.on('pageerror',lambda e:print('ERR',str(e)[:900]));g.goto('file://'+L+'/shape.html')
    if not g.evaluate('typeof draw=="function"'):sys.exit(1)
    for j in jobs:
        v,q,t=map(int,j.split(','))
        d=g.evaluate(f'draw({v},{q},{size},{size},.92,{t})');open(f'{L}/out/shape{v}{q}{t}.png','wb').write(base64.b64decode(d.split(',')[1]))
    b.close()
