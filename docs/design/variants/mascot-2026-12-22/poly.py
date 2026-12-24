import sys,base64,threading,http.server,functools,os
from playwright.sync_api import sync_playwright
L,ex,three,size=sys.argv[1],sys.argv[2],sys.argv[3],int(sys.argv[4])
class H(http.server.SimpleHTTPRequestHandler):
    def translate_path(s,p):
        p=p.split('?')[0]
        return os.path.join(three,os.path.basename(p)) if p.startswith('/three/') else os.path.join(L,os.path.basename(p))
    def log_message(s,*a):pass
srv=http.server.ThreadingHTTPServer(('127.0.0.1',0),H);threading.Thread(target=srv.serve_forever,daemon=True).start()
with sync_playwright() as p:
    b=p.chromium.launch(executable_path=ex,args=['--use-angle=metal','--enable-gpu','--ignore-gpu-blocklist']);g=b.new_page(viewport={'width':1200,'height':1200});g.on('pageerror',lambda e:print('ERR',str(e)[:600]));g.on('console',lambda m:print(m.text[:300]) if m.type=='error' else None)
    g.goto(f'http://127.0.0.1:{srv.server_port}/poly.html');g.wait_for_function('window.ready',timeout=15000)
    for k in(0,1):
        for j in(0,1):open(f'{L}/out/zoo{k+3}{j}.png','wb').write(base64.b64decode(g.evaluate(f'draw({k},{j},{size})').split(',')[1]))
    b.close()
