# 离线模型下载与核验

这一步在有网时完成。将压缩包完整解到本机独立可写目录，例如 `D:\GPUExam`。以下命令在解压后的根目录执行，那里应能直接看到 `setup`、`exam8`、`course_data`。只使用 Python 3.12 及以上标准库，不需要 pip、全局 Ollama 服务或管理员权限。

## 1　准备两个模型

模型文件合计 12,302,463,395 字节，约 11.46 GiB。解压后建议同一分区再留 15 GiB 以上可用空间，另外为系统分页保留空间。主模型单个文件超过 4 GiB，请用 NTFS 或 exFAT 分区。下载前先退出本包的答题程序，不要同时运行两份下载器。

~~~powershell
Set-Location -LiteralPath 'D:\GPUExam'
python -IB -X utf8 setup\models.py probe
python -IB -X utf8 setup\models.py download
python -IB -X utf8 setup\models.py verify
~~~

若使用 Python 启动器，可将每行的 `python` 换成 `py -3.12`，或本机已安装的同版本入口。

- `probe` 可选。联网读取元数据与每种大文件的前 32 字节，不保存权重。它只能说明当前网络能读到预期内容的小段。
- `download` 按原版固定的文件名和 SHA-256 下载，先准备向量模型，再准备主模型。大文件分段请求，网络中断后重跑同一行可接续已写入的 `.part` 文件。下载完成并通过全文件哈希检查后，才改成正式文件名。已存在且匹配的正式文件自动跳过，文件不匹配会停止，不自动覆盖。
- `verify` 只读本包内的文件，离线检查讲义索引版本、6 个文件的精确字节数和完整 SHA-256，不启动模型。完成后用 `$LASTEXITCODE` 查看退出码，`0` 为本次命令成功。仅有 `probe` 或单个模型检查成功不足以确认全部文件已齐。
- 可分别运行 `python -IB -X utf8 setup\models.py download --only embedding` 或 `python -IB -X utf8 setup\models.py download --only inkling`。两项准备完毕后再跑不带 `--only` 的完整 `verify`。

只需要 Inkling 主答与 Qwen 向量模型。向量模型由包内 Ollama 在本地加载，模型目录为本包的 `models`。无需另下 Qwen 聊天模型，也不用将权重放进用户目录的 .ollama。

## 2　主模型手动下载

1. 访问 [Unsloth 的 Inkling 2 Mini 指定量化文件](https://huggingface.co/unsloth/Inkling-2-Mini-GGUF/blob/main/Inkling-2-Mini-UD-IQ3_XXS.gguf)，或使用[本次验证的固定提交下载链接](https://huggingface.co/unsloth/Inkling-2-Mini-GGUF/resolve/8078d149286eec7193795413b9e0643da6d11fa1/Inkling-2-Mini-UD-IQ3_XXS.gguf?download=true)。
2. 确认文件为 `Inkling-2-Mini-UD-IQ3_XXS.gguf`，大小 11,663,310,784 字节。把它放到 `exam8\cudaStudy\trio\` 目录。保持文件名不变。改名后的其他量化文件、网页和 Git LFS 指针都不能代替。
3. 运行 `python -IB -X utf8 setup\models.py verify --only inkling`。SHA-256 应为 `fd9ccedae17c1bb89744612fbb46730b5275f2a342133d0419776bd1ae311657`。

## 3　向量模型备用准备

[Ollama 的 qwen3-embedding:0.6b](https://ollama.com/library/qwen3-embedding:0.6b) 负责讲义向量检索。建议直接执行 `download --only embedding`。若目标机不能联网，可在另一台能访问下载源的机器上解压同一份包并运行该命令，再复制**该副本中的** `models` 目录到目标机包根，保留层级。若主模型也已在那里下载，可同时复制上面的 GGUF。切勿用全局模型目录覆盖本包。

如只能从浏览器取文件，可在 `models\blobs` 中按下表手动保存三份官方文件。文件名为 `sha256-` 加表中完整哈希，无扩展名。对元数据应直接另存原始响应，不能复制网页文字、改变换行或格式。三份都放对后，再执行 `python -IB -X utf8 setup\models.py download --only embedding`。这个命令会复核现有文件，并从已校验的上游清单生成两种本地标签。只有标签缺失时不请求网络。

| 来源 | 字节 | SHA-256 |
|---|---:|---|
| [上游清单](https://registry.ollama.ai/v2/library/qwen3-embedding/manifests/0.6b) | 530 | `ac6da0dfba84a81fdbfbaf330198c33cd77c4cdfc53e8bc50eb581914a15621d` |
| [配置](https://registry.ollama.ai/v2/library/qwen3-embedding/blobs/sha256:9202febed9e2dadac14bca089be90864571336fa9f4375b690a26ed548957fde) | 266 | `9202febed9e2dadac14bca089be90864571336fa9f4375b690a26ed548957fde` |
| [向量权重](https://registry.ollama.ai/v2/library/qwen3-embedding/blobs/sha256:06507c7b42688469c4e7298b0a1e16deff06caf291cf0a5b278c308249c3e439) | 639,150,592 | `06507c7b42688469c4e7298b0a1e16deff06caf291cf0a5b278c308249c3e439` |

本包使用的 Ollama 还需要以下两个标签。完整向量部署共 5 个文件，包含上表中 3 个文件和这 2 个标签。保留各自路径，注意两层域名不同。

- **V2 标签**　`models\manifests-v2\ollama.com\library\qwen3-embedding\0.6b` 与上游清单逐字节相同，530 字节，SHA-256 为 `ac6da0dfba84a81fdbfbaf330198c33cd77c4cdfc53e8bc50eb581914a15621d`。它决定本包向量服务通过 `/api/tags` 报告的版本，需要与 `course_data\library.json` 的 digest 一致。
- **兼容标签**　`models\manifests\registry.ollama.ai\library\qwen3-embedding\0.6b` 有 693 字节，SHA-256 为 `d84267e5df12e19a8be357ab23b88966d61137226724f399707dee270cebccd3`。它包含指向上游清单的额外文件层。

若只复制了兼容标签，模型可能出现在列表中，实际报告的却是 `d84267…`，讲义向量检索会失效。退出程序，在包根执行 `python -IB -X utf8 setup\models.py download --only embedding`，再执行 `python -IB -X utf8 setup\models.py verify`。检查通过后重新启动。请勿把两个标签互相覆盖，也不要修改讲义索引。

## 4　诊断与交付前检查

- `verify` 报缺少文件时，先看输出的绝对路径，检查是否解压成多层目录、文件名是否带了 `(1)` 或隐藏后缀。若 `course_data\library.json` 缺失，请先完整解压正式包。
- 下载遇到超时、403/429、证书错误或范围响应不符合预期时，先试 `probe`，检查网络能否访问 Hugging Face、Ollama Registry 和它们跳转的下载 CDN。也可换一台能正常访问的机器准备。请保留 TLS 与文件哈希检查。
- 正式文件或完整的 `.part` 哈希不符时，先记录路径并将不匹配的那一个备份移出包目录，重新准备对应模型。未下载完的正常 `.part` 保留即可续传。上游版本若已更新，请从已核验的旧副本复制，不要改脚本里的期望值。
- 完成 `verify` 后，断开外网，用包内 21 入口启动，先做一次讲义检索，确认显示向量检索模式，再提交一道真实问题。若只能进行关键词检索，检查向量文件、可用内存、包内 `bin\ollama.exe` 运行依赖及其模型版本。向量检索不可用时仍可能得到答案，应分开核实。
- 离线答题无需再运行 `probe` 或 `download`。模型文件校验通过只能确认版本与完整性，实际显存、内存占用及 4K/8K 切换以目标机运行测试为准。
