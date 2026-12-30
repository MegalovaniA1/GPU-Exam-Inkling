# 公开版迁移说明

v2026.12.30.8 换用了新的课程数据和索引。旧补丁不能移除已有安装中的资料，请保留旧目录，另装公开版。首次安装和各平台命令见 [README](README.md#install)。

1. 等答题结束，保存草稿并退出旧服务，保留原有目录与试卷。
2. 下载[同版完整包](https://github.com/MegalovaniA1/GPU-Exam-Inkling/releases/download/v2026.12.30.8/GPU-Exam-Inkling.zip)和[校验文件](https://github.com/MegalovaniA1/GPU-Exam-Inkling/releases/download/v2026.12.30.8/GPU-Exam-Inkling.zip.sha256)。校验 SHA-256 后解压到新目录。
3. 在含有安装脚本的新目录运行准备命令。把示例路径替换成旧运行目录的绝对路径。若原先用过自定义路径，请使用旧的实际运行目录。没有可复用的模型时，去掉 --reuse 及其路径。
4. 完成离线自测后从新目录启动，核对讲义能打开、首页无往年题入口，模型处于就绪状态。新目录不会带入旧试卷或答题记录。

### Windows PowerShell

~~~powershell
.\install.cmd --prepare-only --reuse "D:\旧版\.portable\GPUExam"
.\install.cmd --offline --check
.\install.cmd --offline --smoke
~~~

### macOS

~~~sh
bash ./install.command --prepare-only --reuse "/Volumes/资料/旧版/.portable/GPUExam"
bash ./install.command --offline --check
bash ./install.command --offline --smoke
~~~

复用时安装器会核对模型，可能通过硬链接共享大文件，请勿直接改写权重。任一步失败请保留现场，按 [到机检查](docs/portable-tests.md)排查。不要将旧分片、旧补丁或旧运行目录覆盖进新目录。
