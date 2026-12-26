# CNK-R-Modpack

面向 CDDA 最新实验版的简体中文 Mod 合集。汉化协作沿用 [ParaTranz 项目 2240](https://paratranz.cn/projects/2240)。

## 给玩家

在 GitHub Releases 选择标注了相应实验版号的测试包，下载 **CNK-R-Modpack.zip**。压缩包包含完整 Mod。将包内 `mods/` 下需要的 Mod 目录复制到游戏的 `data/mods/`，创建世界时按需启用，注意依赖。更新前备份存档，先移走同名旧 Mod，避免残留文件。

### 已收录的 Mod

下表列出各 Mod 在游戏中的依赖。测试结果见[游戏兼容性记录](https://github.com/waveyl/CNK-R-Modpack/actions/workflows/compatibility.yml)。发布包对应的版本以包内 `适配版本.txt` 为准。

| 名称 | 目录 | 游戏 ID | 需要先启用 |
| --- | --- | --- | --- |
| 追加 - VOICEROID | [VOICEROID+Ex_mod](mods/VOICEROID+Ex_mod/) | `VOICEROID_mod` | 游戏本体 |
| 召唤 - NPC VOICEROIDs | [NPC_VOICEROIDs](mods/NPC_VOICEROIDs/) | `NPC_kiritan` | 追加 - VOICEROID |
| 东方Project职业模组 | [Cataclysm-DDA-Touhou-Mod](mods/Cataclysm-DDA-Touhou-Mod/) | `Touhou` | 游戏本体 |
| 东方Project职业模组扩展包 | [Cataclysm-DDA-Touhou-Expansion](mods/Cataclysm-DDA-Touhou-Expansion/) | `Touhou_expansion` | 东方Project职业模组 |
| 奥术：诡秘万古（Standing-Storm 版） | [Arcana-Standing-Storm](mods/Arcana-Standing-Storm/) | `Arcana` | 游戏本体 |
| 武道绝学·重生 | [Martial-Mastery-Reborn](mods/Martial-Mastery-Reborn/) | `perk_melee_system_northen_raider` | 游戏本体 |
| 幸存者心声 | [Survivor_Minds](mods/Survivor_Minds/) | `survivor_minds` | 游戏本体 |
| 后室扩展 | [Backrooms_Expanded](mods/Backrooms_Expanded/) | `backrooms_expanded` | 游戏自带的「后室」 |
| 睡眠重生 | [Sleepscumming](mods/Sleepscumming/) | `sleepscumming` | 游戏本体 |
| Standing-Storm的全面调整mod | [CDDA-Personal-Tweaks](mods/CDDA-Personal-Tweaks/) | `CDDA_personal_tweaks` | 游戏本体、游戏自带的「特色升级能力」 |

多个版本的奥术可能共用游戏 ID `Arcana`，请只安装其中一个。

「武道绝学·重生」与游戏自带的「武道绝学」（`perk_melee_system`）共用部分招式和菜单，建议只启用其中一个。

**【幸存者心声】加布里埃尔**　选择这个开局场景时，加布里埃尔会替代避难所里的随机初始 NPC。你可以通过对话招募他。

若在作者分支启用 NPC 自主行为，幸存者还可能在晨间日记里写到自己的孤独或恐惧。

**后室扩展**　「后室」会替换常规世界地图，建议单独建世界。搭配「幸存者心声」时，沿途可见粉笔标记，还能在失守的营地找到遇难者日记。

手电筒、工作灯等强光源能灼伤笑魇，范围取决于光源种类和遮挡。手持开启的紫外线手电筒时，10 格内看得见的笑魇会受到双倍灼伤。

**睡眠重生**　开局时可选永久死亡（默认）、保留物品、掉落物品或魂系惩罚，每个角色只能选一次。后三种模式从首次入睡起生效，死后在上次入睡处复活。请勿与上游任一独立版本同时启用。

**Standing-Storm的全面调整mod**　对角色成长、医疗、装备、变异和世界生成等做了大量改动。整体倾向于放慢游戏节奏、提高生存难度，同时拓展角色后期的成长空间，强化部分装备。详见[修改说明](mods/CDDA-Personal-Tweaks/修改说明.txt)。

### 上游仓库

- [YASUYASUYASUYASU/VOICEROID-Ex_mod](https://github.com/YASUYASUYASUYASU/VOICEROID-Ex_mod)
- [hagetawashi/CDDA_NPC_VOICEROIDs](https://github.com/hagetawashi/CDDA_NPC_VOICEROIDs)
- [RedMisao/Cataclysm-DDA-Touhou-Mod](https://github.com/RedMisao/Cataclysm-DDA-Touhou-Mod)
- [RedMisao/Cataclysm-DDA-Touhou-Expansion](https://github.com/RedMisao/Cataclysm-DDA-Touhou-Expansion)
- [Standing-Storm/cdda-arcana-mod](https://github.com/Standing-Storm/cdda-arcana-mod)
- [healedworrior-glitch/Martial-Mastery-Reborn](https://github.com/healedworrior-glitch/Martial-Mastery-Reborn)
- [XbroBuildz/cdda-mods](https://github.com/XbroBuildz/cdda-mods)
- [Standing-Storm/sleepscumming](https://github.com/Standing-Storm/sleepscumming)
- [Standing-Storm/CDDA-Personal-Tweaks](https://github.com/Standing-Storm/CDDA-Personal-Tweaks)
