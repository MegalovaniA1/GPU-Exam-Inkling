"""Text-only regression fixtures. No model or reference keys are required."""
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from paper_split import split_text, strip_answers


class SplitText(unittest.TestCase):
    def test_scope_and_members_are_not_choices(self):
        code = 'A::load(x);\nB::store(y);\nA.x=3;\nB.y=4;'
        text = 'K01 单选\n检查这段代码\n'+code+'\nA. 原地\nB. 复制'
        q, = split_text(text)['items']
        self.assertIn(code,q['q'])
        self.assertEqual(q['warnings'],[])

    def test_shipped_markdown(self):
        # The two paper JSON files contain prompts only. Markdown puts the instruction
        # in the preamble and each type in a heading. Compare every character of code.
        for name in 'DF':
            path = HERE.parent / 'ExamDF' / 'papers' / (name + '.md')
            with self.subTest(name=name):
                prompts = json.loads(path.with_suffix('.json').read_bytes())
                got = split_text(path.read_text(encoding='utf8'))['items']
                self.assertEqual(len(got), 50)
                for src, parsed in zip(prompts, got, strict=True):
                    self.assertEqual(src['id'], parsed['id'])
                    self.assertEqual(src['q'].split('\n', 1)[1],
                                     '【'+parsed['kind']+'】'+parsed['q'])
                    self.assertFalse(parsed['warnings'])

    def test_html_style(self):
        q = '判断\nif (t < 32) {\n  y = x & 1;\n}\nA. 一\nB. 二'
        parsed = split_text('F01 · 单选\n'+q+'\nF02 · 不定项\n题干\nA. 一\nB. 二')['items']
        self.assertEqual([i['kind'] for i in parsed], ['单选','不定项'])
        self.assertEqual(parsed[0]['q'], q)

    def test_multiple_plain_types(self):
        text = ('一、单项选择题（共 2 题）\n第 1 题：哪一个？\nＡ．甲 Ｂ．乙\n'
                '（2）下一问？\n(A) a\n(B) b\n'
                '二、多选题\n3、选出正确项： A.甲 B.乙 C.丙 D.丁\n'
                '第十一题【问答】请给出原因。')
        parsed = split_text(text)['items']
        self.assertEqual([i['id'] for i in parsed], ['1','2','3','11'])
        self.assertEqual([i['kind'] for i in parsed], ['单选','单选','多选','问答'])
        self.assertEqual(parsed[0]['q'], '哪一个？\nA. 甲\nB. 乙')
        self.assertTrue(parsed[2]['q'].endswith('D. 丁'))

    def test_ocr_dot_and_markdown_list(self):
        text = ('1 · 每个线程块包含几个线程？\nA · 1\nB · 32\n'
                '## 第2题（多选题）\n选哪些？\n- A. 一\n- B. 二\n- C. 三')
        got = split_text(text)['items']
        self.assertEqual([x['id'] for x in got],['1','2'])
        self.assertEqual(got[0]['q'],'每个线程块包含几个线程？\nA. 1\nB. 32')
        self.assertEqual(got[1]['kind'],'多选')
        self.assertEqual(got[1]['q'],'选哪些？\nA. 一\nB. 二\nC. 三')

    def test_markdown_and_inline_questions(self):
        text = ('```markdown\n1. [单选] 若 x &lt; 0？ A. 0.25 B. 1.5 '
                '2. 【多选】第二题？ A. 甲 B. 乙\n```')
        got = split_text(text)['items']
        self.assertEqual([x['q'] for x in got],
                         ['若 x < 0？\nA. 0.25\nB. 1.5','第二题？\nA. 甲\nB. 乙'])

    def test_ocr_split_digits_and_typed_markers(self):
        src = ('９，〖 单 选 〕 第一问？\nA. 01\nB. 02\n'
               '1 0 · （单选 〗 第二问？\nA. 00\nB. 33\n'
               '1 1,〔 不 定 项 选 择 题 〕 第三问？\nA. 0\nB. 1\n'
               'Q 1 2 ． [多 项 选 择] 第四问？\nA. a\nB. b\n'
               'Q13 单选\n最后一问？\nA. x\nB. y')
        result = split_text(src)
        self.assertFalse(result['warnings'])
        self.assertEqual([(i['id'],i['kind']) for i in result['items']],
                         [('9','单选'),('10','单选'),('11','不定项'),('Q12','多选'),('Q13','单选')])
        self.assertEqual(result['items'][1]['q'],'第二问？\nA. 00\nB. 33')

    def test_wrapped_list_is_not_a_question(self):
        for line in ('6、8、22 读 x[t]。','1 3、8、22 读 x[t]。','21、23、31读 x[t]。'):
            with self.subTest(line=line):
                stem = '线程 0、3、\n'+line+'\n访存几次？\nA. 1\nB. 2'
                items = split_text('12. 【单选】'+stem+'\n13、3 个块共多少线程？\nA. 5\nB. 6')['items']
                self.assertEqual([i['id'] for i in items],['12','13'])
                self.assertEqual(items[0]['q'],stem)
                self.assertTrue(items[1]['q'].startswith('3 个块'))

    def test_continuation_does_not_renumber_data(self):
        stem = ('当前使用了\n8 个 SM，每个可驻留线程块的上限为\n'
                '1 个以上，比较不同的\n2 种调度方式？\nA. 同\nB. 异')
        items = split_text('5. 【多选】'+stem+'\n6   . 有几种？\nA. 3\nB. 7\n7 新题？')['items']
        self.assertEqual([i['id'] for i in items],['5','6','7'])
        self.assertEqual(items[0]['q'],stem)
        self.assertEqual(items[1]['q'],'有几种？\nA. 3\nB. 7')

    def test_bare_number_in_open_choice_stem(self):
        text = ('11. 单选题\n若可用数值为\n'
                '4 种情况，计算结果？\nA. 3\nB. 4\n'
                '12 另一道题？\n13 还需核对？')
        items = split_text(text)['items']
        self.assertEqual([i['id'] for i in items],['11','12','13'])
        self.assertIn('4 种情况',items[0]['q'])

    def test_ocr_markers_do_not_modify_code_or_units(self):
        lines = ('12，34 与 56 如何解释？\n~~~cpp\n'
                 '1 5，〖 单选 〕 __global__ void x();\n'
                 'A[i] = inp[j + 2];\n~~~\nA. 1 2\nB. 0xB1')
        items = split_text('Q12 单选题\n'+lines+'\nQ13 多选题\n3.14 有何区别？')['items']
        self.assertEqual([i['id'] for i in items],['Q12','Q13'])
        self.assertEqual(items[1]['q'],'3.14 有何区别？')
        self.assertIn('1 5，〖 单选 〕 __global__ void x();',items[0]['q'])
        self.assertIn('12，34 与 56',items[0]['q'])
        self.assertTrue(items[0]['q'].endswith('A. 1 2\nB. 0xB1'))

    def test_out_of_order_preserves_source(self):
        result = split_text('8. 【单选】甲？\nA. 乙\nB. 丙\n7. 【多选】丁？\nA. 戊\nB. 己')
        self.assertEqual([i['id'] for i in result['items']], ['8','7'])
        self.assertTrue(any('顺序' in w for w in result['warnings']))
        self.assertNotIn('丁',result['items'][0]['q'])

    def test_code_fence_shared_range(self):
        text = ('第1至2题共用以下代码：\n~~~cpp\n'
                '1. int z = 0;\n2. x = a[0] & y;\n'
                'printf("答案：A");\n~~~\n第1题 读了什么？\nA. a\nB. b\n'
                '第2题 写了什么？\nA. x\nB. y\n第3题 CUDA 指什么？')
        got = split_text(text)['items']
        self.assertEqual(len(got),3)
        self.assertIn('2. x = a[0] & y;',got[0]['q'])
        self.assertIn('printf("答案：A");',got[1]['q'])
        self.assertNotIn('x = a[0]',got[2]['q'])
        self.assertNotIn('读了什么', got[1]['q'])

    def test_shared_after_item_and_non_contiguous(self):
        text = ('1. 首题？\nF02、F04 题共用以下代码：\n'
                'float **x, **y;\nF02 次题？\nF03 单独题？\nF04 末题？')
        got = split_text(text)['items']
        self.assertEqual(len(got),4)
        self.assertEqual(['float **x, **y;' in x['q'] for x in got], [False,True,False,True])

    def test_no_split_on_cuda_or_float(self):
        src = ('01: int t = threadIdx.x;\n'
               '02: if (t < 32) {\n3. y[t]++;\n04: }\n'
               '1.0f * val;\nA.x = 0;\n'
               '32 个 lane 中，多少个被使用？')
        got = split_text('1. 下面代码中\n'+src+'\nA. 16\nB. 32\n2. 下一题？')['items']
        self.assertEqual(len(got),2)
        self.assertIn(src,got[0]['q'])

    def test_wrapped_gpu_terms(self):
        stem = ('以下哪一个说法正确？\nL1 cache 与\nL2 cache 在\nSM80 中如何处理\n'
                'FP32 和\nINT8 的访问？\nA. 相同\nB. 不同')
        raw = '第1小题 '+stem+'\nF02 · 单选\n下一题？\nA. 是\nB. 否'
        got = split_text(raw)['items']
        self.assertEqual([x['id'] for x in got], ['1','F02'])
        self.assertEqual(got[0]['q'],stem)

    def test_embedded_keys_and_rationale(self):
        raw = '题目 1. 首题？\nA. 甲\nB. 乙\n**正确答案：乙**\n解析：不保留\n1. 不保留\n'
        raw += '第2题 [判断题] 是否一致？\n【答案】 否\n解析：不保留\n题目3. 末题？\nA.甲 B.乙 答案：B'
        parsed = split_text(raw)
        self.assertTrue(parsed['warnings'])
        self.assertEqual([x['q'] for x in parsed['items']],
                         ['首题？\nA. 甲\nB. 乙','是否一致？','末题？\nA. 甲\nB. 乙'])

    def test_tail_keys(self):
        raw = '1. 题干甲\nA. X\nB. Y\n2. 题干乙\nA. Z\nB. W'
        for tail in ['答案与解析\n1. W', '参考答案表\n1 A 2 B', '1. A\n2. B',
                     '1:A 2:BC', '第 1 题 A\n第 2 题 B', 'Answer Key\n1. A and B',
                     '| 题号 | 1 | 2 |\n| 答案 | A | B |',
                     '参考答案\n1. A 解析：说明\n2. B 解析：说明','１．Ａ ２．Ｂ']:
            with self.subTest(tail=tail):
                result = split_text(raw+'\n'+tail)
                self.assertEqual([i['q'] for i in result['items']],['题干甲\nA. X\nB. Y','题干乙\nA. Z\nB. W'])
                self.assertTrue(result['warnings'])

    def test_keep_answer_request_and_printed_values(self):
        first = ('请选择正确答案：\n# include <stdio.h>\n'
                 'printf("答案：%d",x);\nA. 答案：1\nB. 答案：2')
        text = ('1. '+first+'\n答案与解析：A\n2. 下一题？\n'
                'A. 一（正确答案）\nB. 二\n参考答案：A')
        result = split_text(text)
        self.assertEqual([i['q'] for i in result['items']],[first,'下一题？\nA. 一\nB. 二'])
        self.assertTrue(result['warnings'])

    def test_dont_assign_operands_as_shared_question_range(self):
        src = '1. 3、4 个线程共用数据，哪个说法正确？\nA. 一\nB. 二'
        self.assertEqual(split_text(src)['items'][0]['q'],src[3:])

    def test_single_json_text_cleanup(self):
        q = '有何作用？\n  printf("答案：A");\nA. xxx\nB. yyy'
        for extra in ('\n解析：测试', '\n【参考答案】A', '\n正确选项: B', ' 答案：B', '\nSolution: B'):
            with self.subTest(extra=extra):
                body,warnings = strip_answers(q+extra)
                self.assertEqual(body,q)
                self.assertTrue(warnings)
        self.assertEqual(strip_answers(q), (q,[]))
        self.assertNotIn('✓',strip_answers('选择？\nA. 甲 ✓\nB. 乙')[0])

    def test_unmarked_and_duplicates(self):
        self.assertTrue(split_text('未编号的问题\nA. 不变\nB. 变')['items'][0]['warnings'])
        self.assertTrue(split_text('1. 首题？\n1. 另一题？')['items'][1]['warnings'])
        self.assertTrue(split_text('1. 单选题\n首题？\nA. 不变\nD. 变化')['items'][0]['warnings'])
        self.assertTrue(split_text('1. 一个问题\n~~~cpp\nint x=0;')['warnings'])

    def test_limits(self):
        for text in ('', '   ', 'a'*12_500, 'b'*1_200_001, '答案表\n1.A',
                     '\n'.join(f'{i}. 问题' for i in range(301))):
            with self.assertRaises(ValueError):
                split_text(text)


if __name__ == '__main__':
    unittest.main()
