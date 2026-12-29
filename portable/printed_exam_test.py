"""Printed exam inputs must not mutate misleading tokens or pure source."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from printed_exam import format_rows,Reader

def lines(text,conf=.96):
    return [[s,conf,10,i*36,100,i*36+25] for i,s in enumerate(text.splitlines())]

class TestPrinted(unittest.TestCase):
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
