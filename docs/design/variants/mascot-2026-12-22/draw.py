import sys
from playwright.sync_api import sync_playwright
L,ex=sys.argv[1:3]
with sync_playwright() as p:
    b=p.chromium.launch(executable_path=ex);g=b.new_page(viewport={'width':860,'height':860});g.on('pageerror',lambda e:print('ERR',e));g.goto(f'file://{L}/draw.html')
    for k in range(3):
        for j in(0,1):g.evaluate(f'show({k},{j})');g.screenshot(path=f'{L}/out/zoo{k+5}{j}.png',omit_background=True)
    b.close()
