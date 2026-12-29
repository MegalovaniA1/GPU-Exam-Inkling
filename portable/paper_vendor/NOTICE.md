# PDF.js 离线依赖

[Mozilla PDF.js](https://github.com/mozilla/pdf.js) 随包发行版本为 [pdfjs-dist 6.5.438](https://www.npmjs.com/package/pdfjs-dist/v/6.5.438)，主代码许可为 [Apache License 2.0](LICENSE-pdfjs.txt)。

本目录从上游 [npm 发布包](https://registry.npmjs.org/pdfjs-dist/-/pdfjs-dist-6.5.438.tgz) 按文件复制，内容保持原样。发布包完整性校验值为

```
sha512-vg8Pw1x+AFKy4AMDvhuWl5cOYV8d698UoEANoFFhc79hqXDnZQqnOXoxw3HG907WHOg1JYOvLhP756boddFxpA==
```

- 浏览器主模块、解析线程和渲染线程来自 `legacy/build`。未引入表单脚本执行器或 QuickJS。
- 中文等字符映射、标准字体、色彩描述、图片解码依赖来自 `cmaps`、`standard_fonts`、`iccs` 和 `wasm`。每个组件的版权声明和许可均随本目录中的 `LICENSE*.txt` 分发。
- [SHA256SUMS.txt](SHA256SUMS.txt) 每行记录文件摘要、当前文件名和上游包内路径。资源集中于同一层，原许可文件按来源更名以避免重名。
- 试卷导入只从本机同源服务加载这些资源。OCR 使用当前本机服务的 `/api/ocr/text`。
