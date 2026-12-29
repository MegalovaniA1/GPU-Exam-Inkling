"""Optional presentation layer for the independent exam page. No extra HTTP endpoint."""
from pathlib import Path
from urllib.parse import urlsplit
import sys
HERE=Path(__file__).resolve().parent
BASE=HERE.parent
sys.path.insert(0,str(BASE/'Simple'))
import single_question as single

class PhotoPage(single.SinglePage):
    def reply(self,data,typ='application/json; charset=utf-8',code=200):
        if typ.startswith('text/html') and urlsplit(self.path).path=='/' and isinstance(data,bytes):
            try:
                css=(HERE/'camera.css').read_bytes()
                js=(HERE/'camera.js').read_bytes()
                panel=(HERE/'camera.html').read_bytes()
            except OSError:
                # Existing text and screenshot inputs must remain usable.
                print('拍照组件不完整，仍可使用截图识题。',flush=True)
            else:
                data=data.replace(b'</head>',b'<style>'+css+b'</style></head>',1)
                data=data.replace(b'</body>',panel+b'<script>'+js+b'</script></body>',1)
        return super().reply(data,typ,code)

def install():
    single.SinglePage=PhotoPage
    return single.install()

if __name__=='__main__':
    single.SinglePage=PhotoPage
    single.run()
