<p align="center"><img src="assets/icon_128.png" width="96" alt="译图"></p>

<h1 align="center">译图</h1>

<p align="center">把商品图片里的<b>中文</b>识别出来，翻译成<b>英文</b>，抹掉原文后在<b>原位置</b>写上英文。<br>
适合跨境电商（TikTok Shop、Shopee 等）上架前处理 1688 / 淘宝货源图。</p>

## 下载安装（Windows 10 / 11）

到 [Releases](https://github.com/zhaoyufangisme/image-translator/releases) 下载 **`译图_安装包_x.y.z.exe`**，双击安装即可：

- 不需要管理员权限，不需要装 Python
- 安装后桌面和开始菜单会出现「译图」图标
- 卸载：开始菜单 →「卸载 译图」，或 Windows 设置 → 应用

## 怎么用

1. **放图片进来**（可以一次放很多张）
   - `Ctrl+V` 粘贴：截图、网页上「复制图片」、文件夹里选中图片后 `Ctrl+C` 都行
   - 直接把图片 / 文件夹**拖进**窗口
   - 点「添加图片」多选
2. 点 **▶ 全部翻译**：所有图片一起识别、翻译（一款产品 9 张图大约十几秒）
3. 点左边缩略图逐张检查；右侧表格**双击英文可修改**，双击 ✔ 可关闭某处不翻译，双击「对齐」可切换左对齐 / 居中
4. 点 **💾 全部保存**（`Ctrl+S`）：选一个位置，所有图片按顺序保存到新建的「译图_日期时间」文件夹里（没有中文的图原样保存，保证一整套不缺图）
   - 也可以只「保存这张」，或「复制译图」后直接粘贴到网页后台

## 翻译引擎

| 引擎 | 是否要 Key | 说明 |
| --- | --- | --- |
| MyMemory（默认） | 不要 | 免费，每天有额度上限 |
| 谷歌 | 不要 | 国内有时被限流，可在「设置」填代理；失败会自动换其他引擎 |
| 百度翻译 | 要 | 最稳定，[百度翻译开放平台](https://fanyi-api.baidu.com/) 注册「通用文本翻译」后在「设置」里填 APP ID / 密钥 |

所有设置只保存在本机 `%APPDATA%\译图\config.json`，不会上传。

## 原理

- 文字识别：[RapidOCR](https://github.com/RapidAI/RapidOCR)（PaddleOCR PP-OCRv3 模型，本地离线运行）
- 抹字修补：OpenCV inpaint
- 写英文：按原文字的位置、颜色、行高自动排版，同级标题统一字号

## 从源码运行 / 打包

```powershell
pip install -r requirements.txt
python yitu.py                                        # 直接运行
powershell -ExecutionPolicy Bypass -File build.ps1    # 打包成 dist\YiTu\ 和 dist\译图_安装包_x.y.z.exe（需要 Inno Setup 6）
```

`scripts/` 里是批量处理的命令行辅助脚本（识别、按译文表渲染、拼缩略图总览、上传图床）。

## 局限

- 文字压在复杂图案上、或花体艺术字时，修补效果会差一些
- 英文统一用 Arial 字体，不还原原图的设计字体
- 机器翻译偶尔不够地道，建议保存前在表格里过一遍
