"""Run with python -IB -X utf8 portable/paper_files_test.py. No network or model."""
from io import BytesIO
import json
from pathlib import Path
import sys
import unittest
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED, ZIP_STORED

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paper_files import MAX_FILE, parse_file

TEXT = '1. 【单选】warp 指什么？\nA. 线程束\nB. 线程块\n2. 【不定项】哪两个？\nA. 一\nB. 二'
ROWS = [
    {'id':'F01','kind':'单选','q':'warp 指什么？\nA. 线程束\nB. 线程块'},
    {'id':'F02','kind':'不定项','q':'哪两个？\nA. 一\nB. 二'},
]


def blob(obj):
    return json.dumps(obj, ensure_ascii=False).encode()


def pack(files, compression=ZIP_STORED):
    buf = BytesIO()
    with ZipFile(buf,'w',compression=compression) as z:
        for k,v in files.items():
            z.writestr(k,v)
    return buf.getvalue()


def word(xml, extras=None):
    data = f'<w:document xmlns:w="urn:test" xmlns:m="urn:math"><w:body>{xml}</w:body></w:document>'
    return pack({'word/document.xml':data, **(extras or {})})


class Files(unittest.TestCase):
    def test_encoding(self):
        for enc in ('utf-8-sig','gb18030','utf-16'):
            with self.subTest(enc=enc):
                items=parse_file('GPU.TXT',TEXT.encode(enc))['items']
                self.assertEqual([x['q'] for x in items],[x['q'] for x in ROWS])

    def test_jsonl_zip_only_selected_paper(self):
        # The practice archive has parallel HTML / Markdown copies and separate solution files.
        source = pack({'数据/题面.jsonl':b'\r\r\n'.join(blob(q) for q in ROWS),
                       '数据/答案解析.json':b'not json',
                       '01 纯题面.html':b'<p>HTML copy</p>',
                       'Markdown/01 纯题面.md':b'MD copy',
                       '02 答案与解析.html':b'hidden',
                       '03 题面与解析对照.html':b'hidden'},ZIP_DEFLATED)
        got=parse_file('all.ZIP',source)
        self.assertEqual(got['items'],[dict(x,warnings=[]) for x in ROWS])
        self.assertIn('题面.jsonl',got['warnings'][0])

    def test_structured_variants(self):
        content={'items':[
            {'id':23,'type':'single','question':'读码','code':'int i = 0;\n  i++;',
             'choices':[{'key':'A','text':'1','correct':True},{'key':'B','text':'2','correct':False}],
             'answer':'SENSITIVE','analysis':'NEVER'},
            {'题号':'Q24','题型':'多选','题干':'选项？\n答案：AB','选项':{'A':'A. 首项','B':'末项'}},
            {'id':'Q25','question':'答？','kind':'问答','solution':'NEVER'},
        ]}
        out=parse_file('paper.json',blob(content))
        self.assertNotIn('SENSITIVE',repr(out))
        self.assertNotIn('NEVER',repr(out))
        a,b,c=out['items']
        self.assertEqual((a['id'],a['kind'],a['q']),('23','单选','读码\nint i = 0;\n  i++;\nA. 1\nB. 2'))
        self.assertEqual((b['id'],b['kind'],b['q']),('Q24','多选','选项？\nA. 首项\nB. 末项'))
        self.assertTrue(b['warnings'])
        self.assertEqual(c['kind'],'问答')
        self.assertEqual(set(a),{'id','kind','q','warnings'})

    def test_json_id_map(self):
        result = parse_file('paper.json',blob({'A1':{'q':'问1','A':0,'B':1},'A2':{'q':'问2'}}))
        self.assertEqual(result['items'][0]['id'],'A1')
        self.assertEqual(result['items'][0]['q'],'问1\nA. 0\nB. 1')

    def test_shared_is_per_item_and_never_carries_over(self):
        graph = 'S → A, B\nA → T\nB → T'
        rows = [{'id':i,'type':'单选','stem':f'问题 {i}？','shared':s,
                 'options':['是','否'],'answer':'SECRET','analysis':'SECRET'}
                for i,s in enumerate((graph,graph,'',None,'  ',None),1)]
        del rows[-1]['shared']
        source = {'questions':rows,'answer_key':{'1':'SECRET'}}
        got = parse_file('卷子_含标准答案.json',blob(source))
        self.assertNotIn('SECRET',repr(got))
        for i,row in enumerate(got['items'],1):
            prefix = graph+'\n' if i <= 2 else ''
            self.assertEqual(row['q'],prefix+f'问题 {i}？\nA. 是\nB. 否')
        self.assertEqual(parse_file('again.json',blob(got))['items'],got['items'])

    def test_shared_code_and_options_in_jsonl_and_zip(self):
        code = 'if (lane < 4) {\r\n    A.x = 1;\r\n    B.x = 2;\r\n}'
        row = {'shared':code,'stem':'哪项成立？','code':'int v = A.x;',
               'options':['v == 1','v == 2']}
        expected = code.replace('\r\n','\n')+'\n哪项成立？\nint v = A.x;\nA. v == 1\nB. v == 2'
        for name,data in [('p.ndjson',blob(row)),('p.zip',pack({'p.jsonl':blob(row)}))]:
            self.assertEqual(parse_file(name,data)['items'][0]['q'],expected)

    def test_shared_already_present_and_similar_number(self):
        rows=[{'shared':'N=1','stem':'N=1\n读数？'}, {'shared':'N=1','stem':'N=10 时呢？'},
              {'shared':'S → T','stem':'哪个入口？\nS → T'}]
        self.assertEqual([r['q'] for r in parse_file('p.json',blob(rows))['items']],
                         ['N=1\n读数？','N=1\nN=10 时呢？','哪个入口？\nS → T'])

    def test_shared_answer_suffix_does_not_consume_question(self):
        row={'shared':'n=32\n参考答案：SECRET\n解析：SECRET','stem':'线程数？','options':['32','64']}
        item=parse_file('test.json',blob(row))['items'][0]
        self.assertEqual(item['q'],'n=32\n线程数？\nA. 32\nB. 64')
        self.assertTrue(item['warnings'])
        self.assertNotIn('SECRET',repr(item))

    def test_shared_limits_and_type(self):
        for shared in [{'answer':'SECRET'},['first','second'],4,'a'*12000]:
            with self.subTest(kind=type(shared)),self.assertRaises(ValueError):
                parse_file('p.json',blob({'stem':'非空','shared':shared}))
        with self.assertRaises(ValueError):
            parse_file('p.json',blob({'stem':'答案：A','shared':'不能只留下材料'}))

    def test_html_non_executing(self):
        data=('''<head><title>secret</title></head><style>secret</style>
            <script src="https://example.invalid">secret</script>
            <section><b>F01 · 单选</b><p>判断以下程序</p><pre>if (t &lt; 32) {\n  y = x &amp; 1;\n}</pre>
            <p>A. 一</p><p>B. 二</p><div hidden>secret</div>
            <div style="display: none">secret</div><span aria-hidden="true">secret</span>
            <div class="solution">secret</div><span class="answer">secret</span><img src="x"></section>''').encode()
        out=parse_file('p.html',data)
        self.assertNotIn('secret',repr(out))
        self.assertIn('if (t < 32) {\n  y = x & 1;\n}',out['items'][0]['q'])
        self.assertEqual(out['items'][0]['id'],'F01')
        self.assertTrue(out['warnings'])
        self.assertEqual(sum('解析' in s for s in out['warnings']),1)

    def test_html_ordered_lists(self):
        data='<ol start="5"><li>题干？<ol type="A"><li>一</li><li>二</li></ol></li><li>下一题？</li></ol>'
        a,b=parse_file('paper.htm',data.encode())['items']
        self.assertEqual([a['id'],b['id']],['5','6'])
        self.assertIn('A. 一\nB. 二',a['q'])

    def test_docx_runs_tables_fields_and_missing_media(self):
        doc=word('''<w:p><w:r><w:t>1. 简</w:t></w:r><w:r><w:t>答</w:t>
           <w:br/><w:t>if (x &lt; 10)</w:t><w:br/><w:tab/><w:t>f(x);</w:t></w:r></w:p>
           <w:tbl><w:tr><w:tc><w:p><w:r><w:t>2. 看图</w:t><w:drawing/></w:r></w:p></w:tc>
           <w:tc><w:p><w:r><w:t>补充条件</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
           <w:p><m:oMath><m:t>formula</m:t></m:oMath></w:p>
           <w:del><w:p><w:r><w:t>deleted</w:t></w:r></w:p></w:del>
           <w:p><w:r><w:instrText>field</w:instrText></w:r></w:p>''')
        out=parse_file('a.docx',doc)
        a,b=out['items']
        self.assertIn('if (x < 10)',a['q'])
        self.assertIn('f(x);',a['q'])
        self.assertIn('补充条件',b['q'])
        self.assertNotIn('deleted',repr(out))
        self.assertNotIn('field',repr(out))
        self.assertTrue(out['warnings'])

    def test_docx_numbering(self):
        nums='''<w:numbering xmlns:w="urn:test">
        <w:abstractNum w:abstractNumId="0">
          <w:lvl w:ilvl="0"><w:numFmt w:val="decimal"/></w:lvl>
          <w:lvl w:ilvl="1"><w:numFmt w:val="upperLetter"/></w:lvl>
        </w:abstractNum><w:num w:numId="1"><w:abstractNumId w:val="0"/>
        <w:lvlOverride w:ilvl="0"><w:startOverride w:val="6"/></w:lvlOverride>
        </w:num></w:numbering>'''
        def p(level,text):
            return (f'<w:p><w:pPr><w:numPr><w:numId w:val="1"/><w:ilvl w:val="{level}"/></w:numPr>'
                    f'</w:pPr><w:r><w:t>{text}</w:t></w:r></w:p>')
        doc=word(''.join(p(0,s)+p(1,'甲')+p(1,'乙') for s in ['问题一','问题二']),{'word/numbering.xml':nums})
        a,b=parse_file('file.docx',doc)['items']
        self.assertEqual([a['id'],b['id']],['6','7'])
        self.assertTrue(all(x['q'].endswith('A. 甲\nB. 乙') for x in [a,b]))

    def test_ignore_invalid_zip_choices(self):
        bad=ZipInfo('link.txt')
        bad.external_attr=0o120777 << 16
        for files in ({'A.json':blob(ROWS),'B.json':blob(ROWS)},
                      {'data/题面.json':blob(ROWS),'exam2/题面.jsonl':blob(ROWS[0])},
                      {'../p.txt':TEXT}, {'/p.txt':TEXT}, {'C:/p.txt':TEXT}, {bad:TEXT}, {'p\n.txt':TEXT},
                      {'p.txt':TEXT,'a/../b':b'x'}, {'nested.zip':pack({'paper.txt':TEXT})},
                      {'答案.json':blob(ROWS)}, {'p.txt':'a'*1_600_000}):
            with self.subTest(keys=list(files)):
                with self.assertRaises(ValueError):
                    parse_file('paper.zip',pack(files,ZIP_DEFLATED))

    def test_reject_encrypted_zip_and_active_xml(self):
        archive=bytearray(pack({'p.txt':TEXT}))
        archive[6] |= 1
        archive[archive.index(b'PK\x01\x02')+8] |= 1
        with self.assertRaisesRegex(ValueError,'加密'):
            parse_file('p.zip',bytes(archive))
        word_xml='<!DOCTYPE document [<!ENTITY test "hidden">]><document><body>&test;</body></document>'
        with self.assertRaisesRegex(ValueError,'XML'):
            parse_file('p.docx',pack({'word/document.xml':word_xml}))
        with self.assertRaises(ValueError):
            parse_file('bad.docx',pack({'word/document.xml':'<!DOCTYPE html><xml/>'}))

    def test_limits_and_bad_input(self):
        cases=[('bad.zip',b'xx'),('bad.docx',pack({'doc.txt':TEXT})),('bad.jsonl',b'{"q":'),('bad.json',b'null'),
               ('a.json',blob([{'answer':'A'}])),('a.json',blob([{'q':'hi','options':[{'correct':True}]}])),
               ('p.txt',b'\x00'), ('p.txt',b''),('p.json',b'{"q":"\\udc00"}'),
               ('p.json',blob([{'q':'hi'}]*301)),('p.json',blob({'q':'x'*12001})),
               ('p.txt',b'x'*(MAX_FILE+1)),('q.py',b'print(0)')]
        for name,data in cases:
            with self.subTest(ext=name,size=len(data)), self.assertRaises(ValueError):
                parse_file(name,data)

    def test_bundled_papers(self):
        folder=Path(__file__).resolve().parents[1]/'ExamDF/papers'
        for name in ('D','F'):
            src=(folder/(name+'.json')).read_bytes()
            rows=json.loads(src)
            got=parse_file(name+'.json',src)
            self.assertEqual([x['q'] for x in got['items']],[x['q'] for x in rows])
            self.assertEqual([x['id'] for x in got['items']],[x['id'] for x in rows])
            self.assertEqual(sum(x['kind']=='多选' for x in got['items']),5)
            md=(folder/(name+'.md')).read_bytes()
            got=parse_file(name+'.md',md)
            self.assertEqual([x['id'] for x in got['items']],[x['id'] for x in rows])
            for item, original in zip(got['items'],rows):
                # The JSON copies prepend instructions. The visible question and code should match.
                self.assertTrue(original['q'].endswith(item['q']),item['id'])


if __name__ == '__main__':
    unittest.main()
