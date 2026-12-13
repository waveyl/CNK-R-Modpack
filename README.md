# CNK-R-Modpack

面向 CDDA 最新实验版的简体中文 Mod 合集。Mod 由维护者手动收录、更新和适配。汉化协作沿用 [ParaTranz 项目 2240](https://paratranz.cn/projects/2240)。

## 给玩家

在 GitHub Releases 选择标注了相应实验版号的测试包，下载 **CNK-R-Modpack.zip**。压缩包包含完整 Mod。将包内 `mods/` 下需要的 Mod 目录复制到游戏的 `data/mods/`，创建世界时按需启用，注意依赖。更新前备份存档，先移走同名旧 Mod，避免残留文件。

发布页的 `translations.zip` 和 `report.json` 供维护者复现构建。

### 已收录的 Mod

首批原文件和译文快照取自旧项目 [0.I 分支的 d7024bd5b](https://github.com/linonetwo/CDDA-Kenan-Modpack-Chinese/tree/d7024bd5b5c7438fcc2c0638b8af72d9483dd351)。下表列出各 Mod 在游戏中的依赖。本轮适配基准为 [CDDA 实验版 2026-12-12-1931](https://github.com/CleverRaven/Cataclysm-DDA/releases/tag/cdda-experimental-2026-12-12-1931)。当前提交的检查结果见 [游戏兼容性记录](https://github.com/waveyl/CNK-R-Modpack/actions/workflows/compatibility.yml)。发布包对应的版本以包内 `适配版本.txt` 为准。

| 名称 | 目录 | 游戏 ID | 需要先启用 |
| --- | --- | --- | --- |
| 追加 - VOICEROID | [VOICEROID+Ex_mod](mods/VOICEROID+Ex_mod/) | `VOICEROID_mod` | 游戏本体 |
| 召唤 - NPC VOICEROIDs | [NPC_VOICEROIDs](mods/NPC_VOICEROIDs/) | `NPC_kiritan` | 追加 - VOICEROID |
| 东方Project职业模组 | [Cataclysm-DDA-Touhou-Mod](mods/Cataclysm-DDA-Touhou-Mod/) | `Touhou` | 游戏本体 |
| 东方Project职业模组扩展包 | [Cataclysm-DDA-Touhou-Expansion](mods/Cataclysm-DDA-Touhou-Expansion/) | `Touhou_expansion` | 东方Project职业模组 |

### 四个 Mod 的适配说明

- VOICEROID 组沿用原职业和 NPC。个人应急包通过一次性事件发放原有物品组。旧太阳能背包按游戏迁移表接到折叠式太阳能板，充电方式跟随新版的部署操作。已撤下的两个实验室场景不再扩展，同一批职业仍可用于现行实验室场景。
- 东方组保留主包与扩展的依赖关系。避难所开局使用新版布局参数，特殊植物通过增量配置加入新版地图。河童迷彩接回耗蓝和关闭流程，兔子特殊事件恢复原设定的 1% 触发条件。辐射侦测对 Magiclysm 和 No Hope 的支持放在可选联动目录。
- 各 Mod 保留上游作者与原说明。hage 的 [NPC_VOICEROIDs 说明](mods/NPC_VOICEROIDs/read%20me.txt) 对修改和再分发有专门要求，列出的例外包括并入 VOICEROID+EX 与紧急修错。本次只处理该 Mod 的兼容性问题。

## 给维护者

### 日常适配

1. 在开发分支把 Mod 放进 `mods/`，连同需要的第三方依赖一起提交。每个 Mod 的 `modinfo.json` 应含唯一的 `MOD_INFO.id`。游戏本体和随游戏提供的依赖可直接写入 `dependencies`。
2. 打开 [Check CDDA compatibility](https://github.com/waveyl/CNK-R-Modpack/actions/workflows/compatibility.yml)，点击 **Run workflow**，选开发分支。版本留空使用最新发布的实验版，也可固定到 `2026-12-12-1931` 等版本。
3. 在 `mod` 填游戏 ID，例如 `Touhou_expansion`。快测只建立含该 Mod 及其依赖的世界，检查原文和汉化两组数据。留空会逐个加载、联合生成世界并执行大地图和事件测试。通过后合入 `main`，Mod 或译文快照变更会自动跑完整联测。
4. 失败时下载运行页的 `compatibility-original-…` 或 `compatibility-chinese-…`。先看 `results.json` 中的组合、版本和报错，再看相应的 `.log`、`.xml`。汉化检查还提供 `report.json`。快测和完整联测使用提交中的词库，均不访问 ParaTranz。

每天北京时间 **06:17**，[Prepare CDDA experimental](https://github.com/waveyl/CNK-R-Modpack/actions/workflows/prepare.yml) 解析上游已发布、提供 Linux 终端包的最新实验版，校验源码提交，编译官方 `cata_test` 并验证原版世界。运行环境按版本、提交、编译脚本和测试代码缓存。仅修改 Mod 数据或译文可复用缓存。新版本尽量复用编译对象。首次运行、缓存失效或上游大改时可能需要完整编译。每日任务不提交代码、不传原文、不发布。

[GitHub 定时任务](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) 可能排队延迟。公开仓库连续 60 天没有活动时，GitHub 会停用定时工作流。回来后可在 Actions 里重新启用，手动运行兼容性检查也会按需准备环境。

常规检查会按依赖验证实际启用的 Mod、生成职业初始物品并测试大地图。四个首发 Mod 的额外用例覆盖背包解包、NPC 对话、打开法术书、迷彩开关和稀有事件。新增 Mod 无需清单。要覆盖专属玩法，可在 [cnkr_test.cpp](ci/probes/cnkr_test.cpp) 中添加名为 `cnkr_游戏ID` 的测试。固定种子的自动测试不覆盖所有剧情分支、长期存档、图形和音效。

### 本地汉化工具

安装 [uv](https://docs.astral.sh/uv/)。在仓库根目录运行以下命令，示例使用 Nushell。初次准备环境需要联网，之后提取、检查、草稿预览和构建都可以离线运行。

```nu
uv sync --locked
uv run modzh --help
uv run --locked python -m unittest discover -s tests -v
```

### 1. 添加或更新 Mod

将完整原始 Mod 放在 `mods/<目录名>/` 中，每个目录对应一个含 `MOD_INFO` 的 Mod。没有上游仓库也可以收录。目录名决定 ParaTranz 文件名，不要求与游戏 ID 相同。例如 `mods/nocts_cata_mod_DDA/` 对应 `nocts_cata_mod_DDA.json`。沿用历史目录名即可复用旧词库，改名前请先核对平台文件名。

```nu
uv run modzh extract
uv run modzh check
uv run modzh build --version 2026-12-12-1931
```

七个命令都可以追加 `--mod 目录名`。本地没有对应快照时，缺译字段保留原文。空合集允许跑检查，不能打包。

手动检查版本兼容性时，可以给 `check` 或 `build` 传入本机 CDDA 程序的路径。可按下例使用。

```nu
uv run modzh check --game 'D:\Games\CDDA\cataclysm-tiles.exe'
```

本地 `--mod` 使用目录名，Actions 快测使用游戏 ID。本地 `--game` 将汉化副本和同仓库依赖放在临时用户目录，分别核对程序退出码、实际加载 ID 和调试日志。临时副本排除 `mod_interactions/`，因为实验版 [`--check-mods` 会无条件加载这个目录](https://github.com/CleverRaven/Cataclysm-DDA/blob/b5129309c2028410613c745a9a677c9544f7b8e6/src/game_io.cpp#L127-L205)。云端通过游戏的世界加载器测试完整文件，按启用的 Mod 决定是否应用联动。原文件、快照和玩家存档保持不变。

### 2. 同步原文与拉取译文

配置好 `Translation` 环境的 `PARATRANZ_TOKEN` 后，推送到 `main` 且 `mods/` 发生变化时，工作流会自动向平台补充新原文。未配置令牌时，推送会显示警告并跳过上传。也可在本地手动执行。令牌只通过环境变量传递，请勿提交。

```nu
$env.PARATRANZ_TOKEN = (input --suppress-output 'ParaTranz Token > ')
uv run modzh sync --dry-run
uv run modzh sync
uv run modzh pull
hide-env PARATRANZ_TOKEN
```

- `sync --dry-run` 读取平台现状并生成 `dist/sync.json`。离线比较两个检出目录可用 `uv run modzh sync --dry-run --baseline ../other-checkout`。
- `sync` 只创建新文件或新词条。旧译文、审核状态和不再出现的原文都留在平台。中断后重新运行会重新读取远端，避免重复提交。若更换 Mod 目录名，会被识别为新的平台文件。
- `pull` 下载平台**最近一次导出**的 UTF-8 成果，读取当前 Mod 的同名词库。先校验选中范围的全部文件，再逐份原子替换 `translations/` 下的快照。缺文件、坏包或网络错误会停止操作。若导出尚未包含最新修改，先在平台重新导出再拉取。
- 保留旧仓库时，可直接将其中 `中文翻译/<目录名>.json` 复制到 `translations/` 作为离线起点。快照可随代码提交，普通构建不会修改它。已有文件请先核对差异。

### 3. 手动让 AI 翻译

```nu
uv run modzh pending
mkdir dist/drafts
cp dist/pending/*.json dist/drafts/
# 让 AI 仅编辑 dist/drafts/ 内词条的 translation 字段
uv run modzh check --drafts dist/drafts
uv run modzh build --drafts dist/drafts
```

`pending` 会重建待译清单。将要编辑的副本保存在单独的目录，不要重复覆盖已有草稿。草稿可仅保留部分词条，处理单个 Mod 时给三条工具命令加相同的 `--mod`。

保留 `key`、`original`、`context`、`current` 和 `stage`，只填写空白的 `translation`。修改原文、覆盖已审核的译文或拿过期草稿覆盖新快照都会触发错误。检查通过后，`dist/import/<目录名>.json` 只含填写过的词条，供你在 ParaTranz 手动**导入翻译**。不要把它当作完整原文文件上传。预览包位于 `dist/preview/`，不会进入正式发布。工具不调用模型，也不向平台写入草稿译文。

### 4. 在 GitHub 手动发布

新仓库使用默认分支 `main`。在 GitHub 创建 `Translation` 环境，将 `PARATRANZ_TOKEN` 存为环境机密，并将该环境的部署分支限制到 `main`。由于需要创建文件和词条，令牌所属账号在项目 2240 中需要管理员或更高权限。详见 [ParaTranz API 文档](https://paratranz.cn/api-docs)。

| 工作流 | 触发条件 | 产物或操作 |
| --- | --- | --- |
| Check | 推送到 main 或提交 PR | 在 Windows 和 Linux 运行测试、检查、分别比较玩家包与译文快照的 ZIP 哈希。PR 额外生成对基准提交的原文差异，无需平台密钥 |
| Add new ParaTranz originals | main 下 mods 发生变动，也可手动重试 | 创建缺失的文件和原文，保存差异报告 |
| Prepare CDDA experimental | 每天北京时间 06:17 或手动 | 预热并验证 Linux 测试环境，运行页提供 7 天有效的环境包 |
| Check CDDA compatibility | main 下 Mod、译文变动或手动 | 并行验证原文和汉化数据，保留 14 天日志 |
| Release CNK-R-Modpack | 在 Actions 页面手动选择 main 并输入适配版号 | 下载译文、打包，用该版游戏测试实际 ZIP，成功后发布 GitHub 预发布版 |

下载或校验失败时停止发布。发布标签指向构建所用的提交，不会自动提交译文或修改分支。要复现历史版本，在该标签的独立检出目录解压 `translations.zip`，再用报告中的 `version` 运行 `uv run --locked modzh build --version 版本号`，比较 `report.json` 的 `sha256`。

## 产物与校验规则

| 路径 | 内容 |
| --- | --- |
| `dist/extract/`、`dist/locations/` | 当前原文与译文、词条所在的全部 JSON Pointer、无法提取的字段警告 |
| `dist/pending/`、`dist/import/` | AI 待译清单、校验后的手动导入文件 |
| `dist/report.json` | 按 Mod 统计的覆盖率、缺译和失效键、标签错误、词库哈希与提取器版本 |
| `dist/CNK-R-Modpack.zip`、`dist/translations.zip` | 玩家安装包和当次使用的本地译文快照 |
| `dist/preview/` | 使用草稿的本地预览包与校验报告 |

打包使用固定版本的 zlib-ng 和 stream-zip，文件按路径排序，使用固定时间和权限，避免系统压缩库差异改变 ZIP 哈希。单 Mod 构建的 ZIP 和报告带有目录名后缀。先检查命令退出状态再使用产物，失败不会用坏包替换上一次的成功包。

1. 每个 Mod 独立匹配。优先复用旧键。常规新键按原文 UTF-8 字节取 MD5，明确的 gettext 语境使用 `ctxt + U+0004 + 原文` 区分。对旧项目中被二次转义的换行，只有上下文含旧目录且还原后的原文 MD5 与键一致时，才在内存中还原原文和译文中的换行。文件移动和数组重排不会改变原文键。相同语境的多处引用共享一条译文。
2. 采用状态 1、3、5、9 的非空译文。未翻译（0）、有疑问（2）、已隐藏（-1）或空译文保留原文。隐藏项不计入覆盖率。覆盖率按可用词条计，已确认保留原文的条目也算已处理。草稿仅开放未翻译和状态为 1 的空译文。
3. 校验格式参数、颜色标签和对话变量。损坏的 JSON、重复键、词条冲突、格式错误会导致命令失败。原始 Mod 和词库在构建中只读，回填后会重新解析并检查其余字段。资源文件按字节复制。中文名称按官方字段的单复数语义写为 `str_sp`。需要保留中文标点或历史原文空格时，在相应文本对象添加 CDDA 的 `//NOLINT(cata-text-style)` 标记，保留译文、上下文和旧键。
4. 遵循 `//I18N` 和 `NO_I18N`。无法识别的类型或从 ID 派生且没有可回填字段的文字会保留原样并写入警告。翻译工具不改 ID、依赖和玩法逻辑。

## 维护提取规则

当前内置 [CDDA 实验版 2026-12-12-1931 提取器](https://github.com/CleverRaven/Cataclysm-DDA/tree/b5129309c2028410613c745a9a677c9544f7b8e6/lang/string_extractor)。提取规则与实际适配的游戏版本分别记录。升级时替换 `src/modzh/_vendor/string_extractor/` 中的官方 Python 文件，排除 `pot_export.py`，更新版本常量、来源及许可说明，运行测试并核对差异后再同步。第三方代码的来源与许可见 [NOTICE](src/modzh/_vendor/NOTICE.md)。
