import sys
from playwright.sync_api import sync_playwright
L,ex=sys.argv[1:3]
with sync_playwright() as p:
    b=p.chromium.launch(executable_path=ex);g=b.new_page(viewport={'width':700,'height':700})
    g.set_content('<style>body{margin:0;background:transparent}</style><div id=a></div>');g.add_script_tag(path=L+'/flat.js')
    for k in(0,1):
        for q in(0,1,2):
            g.evaluate(f'a.innerHTML=svg({k},{q})');g.screenshot(path=f'{L}/out/toy{3+k}{q}.png',omit_background=True)
    b.close()
