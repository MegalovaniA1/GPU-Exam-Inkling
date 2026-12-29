"""Printed exam inputs must not mutate misleading tokens or pure source."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from printed_exam import format_rows,format_photo,Reader

def lines(text,conf=.96):
    return [[s,conf,10,i*36,100,i*36+25] for i,s in enumerate(text.splitlines())]

class TestPrinted(unittest.TestCase):
    def test_scripts_are_not_part_of_the_question(self):
        rows=lines('1. 计算210的值？\nA. 210\nB. 1024')
        rows[0].append([['210','2¹⁰']])
        for data in (format_rows(rows,False),format_photo(dict(rows=rows))):
            self.assertIn('计算210',data['text'])
            self.assertNotIn('¹',data['text'])
            self.assertEqual(data['scripts'],[[1,'210','2¹⁰']])
        self.assertEqual(format_rows(rows,True)['scripts'],[])
        rows[0][0]='int a = 210;'
        self.assertEqual(format_rows(rows,False)['scripts'],[])

    def test_delimiters(self):
        for a,b in [('(A)','(B)'),('（Ａ）','（Ｂ）'),('[A]','[B]')]:
            self.assertEqual(format_photo(dict(rows=lines(f'下列包括\n{a}一\n{b}二')))['text'],
                f'下列包括\n{a} 一\n{b} 二')
            self.assertIsNone(format_rows(lines(f'Test?\n{a} one\n{b} two'),False))
        self.assertIsNone(format_rows(lines('(A).a=4;\n(B).b=3;'),False))

    def test_photo_keeps_uncertainty(self):
        rows=lines('1. 下列方法包括：\n(A)32线程\n()64线程\n(D)两组',.79)
        rows[2][1]=.35
        data=format_photo(dict(rows=rows,rectified=True,detected=True))
        self.assertTrue(data['partial'] and data['photo'])
        self.assertEqual(data['weak'],[1,2,3])
        self.assertEqual(data['text'],'1. 下列方法包括：\n(A) 32线程\n(D) 两组')
        self.assertIsNone(format_photo(dict(rows=lines('A. yes\nB. no'))))
        self.assertIsNone(format_photo(dict(rows=lines('代码是什么？\nint tid = threadIdx.x;'))))
        self.assertIsNone(format_photo(dict(rows=lines('下列方法包括\n(A)第一行\n(B)第二行',.45))))
    def test_code(self):
        for sample in ('A::load(x);\nB::store(x);','A.x=3;\nB.y=4;','int y = a.x;\nif (x) return;\nA::b();'):
            self.assertIsNone(format_rows(lines(sample),False))
    def test_ambiguous_choices(self):
        for s in ('0xFFO','OxFED','1ane','threadldx.x','0x1234u'):
            text='【单选】哪项有误？\nA. 0xFFF\nB. '+s
            self.assertEqual(format_rows(lines(text),False)['text'],text)
    def test_code_in_question(self):
        text='【单选】检查以下语句\nA::load(x);\nB::store(y);\nA.x=3;\nB.y=4;\nA. 3\nB. 4'
        self.assertEqual(format_rows(lines(text),True)['text'],text)
    def test_fallback(self):
        self.assertIsNone(format_rows(lines('单选\nA. 1\nB. 2',.4),False))
        self.assertIsNone(format_rows(lines('用户自定义问题\n帮我查一下'),False))
        self.assertIsNone(Reader(Path('.')).read(b'invalid'))
    def test_footer(self):
        sample=lines('1. 单选\nA. 23\nB. 2/5')
        self.assertTrue(format_rows(sample,True)['text'].endswith('B. 2/5'))
        self.assertNotIn('第1页',format_rows(sample+[['第1页 / 共4页',.93,12,240,144,260]],True)['text'])

if __name__=='__main__':unittest.main()
