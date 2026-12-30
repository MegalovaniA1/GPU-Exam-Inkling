"""Offline cross-question material regression tests. Use python -IB -X utf8."""
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import sys
import unittest
from xml.sax.saxutils import escape
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paper_files import parse_file
from paper_queue import _draft, _restore, request_for, PREFIX
from paper_split import split_text

SETTINGS = dict(auto_check=True, grounded=False)
ALPHA = ('考虑以下程序，输入大小为 18\n'
         '__global__ void rotate(int* z) {\n'
         '    z[pos.col] += pos.row; // PC = L7\n'
         '}')
BETA = 'Read the following code\nint add_one(int x) {return x+1;}'
CHOICES = '\nA. 10\nB. 20'


def rows(text):
    return split_text(text)['items']


def shares(items):
    return ['\n'.join(row['q'].split('\n')[:row.get('shared_lines',0)]) for row in items]


class Groups(unittest.TestCase):
    def test_two_groups_and_no_leak(self):
        text=('11. 第一题？'+CHOICES+'\n'+ALPHA+'\n12. rotate() 的结果？'+CHOICES+
              '\n13. PC=L7 时？'+CHOICES+'\n'+BETA+'\n14. How many calls?'+CHOICES+
              '\n15. What does add_one(2) return?'+CHOICES+
              '\n16. Choose a name.\nA. rotate()\nB. add_one()')
        items=rows(text)
        self.assertEqual(shares(items),['',ALPHA,ALPHA,BETA,BETA,''])
        self.assertEqual(items[0]['q'],'第一题？'+CHOICES)
        self.assertNotIn('第一题',items[1]['q'])
        self.assertNotIn('结果',items[2]['q'])
        self.assertNotIn('PC=',items[3]['q'])
        self.assertNotIn('How many',items[4]['q'])

    def test_numbered_intro_and_prompt_only_has_own_stem(self):
        items=rows('31. '+ALPHA+'\n旧小问？'+CHOICES+'\n答案：A\n解析：测试标识\n'
                   '32. 【单选】该核函数的输出？'+CHOICES+'\n33. 其他题？')
        self.assertEqual(shares(items),[ALPHA,ALPHA,''])
        req=request_for(items[1],SETTINGS)
        self.assertEqual(req['q'],PREFIX+'【单选】'+ALPHA+'\n该核函数的输出？'+CHOICES)
        self.assertNotIn('测试标识',str(req))

    def test_bare_definition_requires_reference(self):
        code='__global__ void clip(int* p) {p[0]=1;}'
        intro='1. 无关？'+CHOICES+'\n'+code+'\n'
        self.assertEqual(shares(rows(intro+'2. clip() 的输出？\n3. clip() 的输入？')),['',code,code])
        for q in ['2. 下一题？','2. 哪个函数？\nA. clip()\nB. foo()']:
            self.assertIn(code,rows(intro+q)[0]['q'])

    def test_program_in_last_option(self):
        text='1. 选择函数？\nA. 无\nB.\n'+ALPHA+'\n2. rotate()另有什么用途？'
        items=rows(text)
        self.assertIn(ALPHA,items[0]['q'])
        self.assertNotIn(ALPHA,items[1]['q'])

    def test_code_after_local_question_and_cover_count(self):
        items=rows('1. 下面程序的输出是什么？\n'+ALPHA+'\n2. 独立题？')
        self.assertIn(ALPHA,items[0]['q'])
        self.assertNotIn(ALPHA,items[1]['q'])
        items=rows('本卷请回答以下30题\n'+ALPHA+'\n1. rotate() 的结果？\n2. 什么是局部性？')
        self.assertNotIn(ALPHA,items[1]['q'])

    def test_qualified_fields_after_established_reference(self):
        t=ALPHA+'\n1. 求结果？\n2. rotate() 的行为？\n3. '
        self.assertEqual(shares(rows(t+'若 pos.col=8 且 pos.row=4 呢？')),[ALPHA]*3)
        for other in ['pos.col=8 呢？','pos.col 和 pos.row 是什么？','pos.col=1 和 other.y=2 的关系？',
                      '独立题，pos.col=2，pos.row=4 的和？','换用另一段代码，rotate() 返回什么？']:
            self.assertEqual(shares(rows(t+other)),[ALPHA,ALPHA,''])
        self.assertEqual(shares(rows(ALPHA+'\n1. 第一题？\n2. pos.col=1，pos.row=2 时？')),[ALPHA,''])

    def test_stops_and_does_not_restart(self):
        for middle in ['2. PC=L8 时？','2. rotate_v2() 的值？','2. 下列名称哪个正确？\nA. rotate()\nB. two()',
                       '2. 上述程序与 anUnrelatedCall() 的关系？','2. 另一个程序 rotate() 的结果？',
                       '2. 一般而言 threadIdx.x 是什么？','二、多选题\n2. rotate() 如何？',
                       'Q2. rotate() 如何？','4. rotate() 如何？']:
            self.assertEqual(shares(rows(ALPHA+'\n1. 首题？\n'+middle+'\n3. rotate() 呢？')),[ALPHA,'',''],middle)

    def test_explicit_scope_and_resets(self):
        for heading in ['第1至2题共用以下材料','阅读以下程序（第1至2题）',
                        '供1～2题使用','Questions 1 through 2 refer to the following code']:
            with self.subTest(heading=heading):
                material=heading+'\n'+ALPHA
                data=material+'\n1. 第一问？\n2. 第二问？\n3. rotate() 如何？\n一、单选题\n1. 重新开始？'
                self.assertEqual(shares(rows(data)),[material,material,'',''])
        data='Q5–Q6 共用以下代码\n'+BETA+'\nQ5. 首题？\nQ6. 第二题？\nQ7. add_one() 的输出？'
        self.assertEqual([bool(x) for x in shares(rows(data))],[True,True,False])
        data='第1至2题共用材料\n'+BETA+'\nA1. 首题？\nB2. 无关？'
        self.assertEqual([bool(x) for x in shares(rows(data))],[True,False])

    def test_count_and_boundary_after_listing(self):
        for desc in ['回答以下两道题','回答下列2题','Use for the next 2 questions']:
            d=desc+'\n'+ALPHA
            self.assertEqual(shares(rows(d+'\n8. 第一问？\n9. 第二问？\n10. rotate() 的值？')),[d,d,''])
        d=ALPHA+'\n根据以上程序回答第8至9题'
        self.assertEqual(shares(rows(d+'\n8. 第一问？\n9. 第二问？\n10. 其他？')),[d,d,''])

    def test_python_and_fenced_code(self):
        code='def multiply(x):\n    return x * 8'
        text='~~~python\n'+code+'\n~~~\n1. Input?\n2. What does multiply(3) return?\n3. Unrelated?'
        self.assertEqual(shares(rows(text)),[code,code,''])

    def test_html_word_markdown(self):
        text=ALPHA+'\n1. 首题？\n2. rotate() 的计算量？'
        lines=text.splitlines()
        html=''.join('<p>'+escape(s)+'</p>' for s in lines)
        buf=BytesIO()
        with ZipFile(buf,'w') as z:
            z.writestr('word/document.xml','<w:document xmlns:w="urn:test"><w:body>'+
                       ''.join('<w:p><w:r><w:t>'+escape(s)+'</w:t></w:r></w:p>' for s in lines)+
                       '</w:body></w:document>')
        for ext,data in [('html',html.encode()),('docx',buf.getvalue()),('md',text.encode())]:
            items=parse_file('x.'+ext,data)['items']
            self.assertEqual(len(items),2)
            self.assertEqual(shares(items)[0],shares(items)[1])
            self.assertIn('void rotate',shares(items)[0])

    def test_json_is_per_row_and_exportable(self):
        src=[dict(id=1, q='首问？',shared=ALPHA),dict(id=2,q=ALPHA+'\n本题？',shared=ALPHA),
             dict(id=3,q='rotate() 如何？'),dict(id=4,q='x\ny',shared_lines=True)]
        def load(x):
            return parse_file('q.json',json.dumps(x).encode())['items']
        data=load(src)
        self.assertEqual(shares(data),[ALPHA,ALPHA,'',''])
        self.assertEqual(data[1]['q'].count(ALPHA),1)
        self.assertEqual(load(data),data)

    def test_restore_old_and_new_metadata(self):
        items=rows(ALPHA+'\n1. 首题？\n2. 该程序的输出？')
        doc=dict(title='test',settings=SETTINGS,items=items)
        draft=_draft(doc,dict(uid='',items=[]))
        draft.update(rev='a',message='')
        self.assertEqual(shares(_restore(deepcopy(draft))['items']),[ALPHA,ALPHA])
        draft['items'][0]['shared_lines']=500
        del draft['items'][1]['shared_lines']
        self.assertEqual(shares(_restore(draft)['items']),['',''])
        self.assertEqual(draft['items'][1]['q'],items[1]['q'])

    def test_no_silent_truncation(self):
        with self.assertRaisesRegex(ValueError,'单题过长'):
            rows(ALPHA+'\n1. 首题？\n2. rotate() 的值？'+'长'*11920)


if __name__=='__main__':
    unittest.main()
