# 构建与静态验收

构建于 2027-01-01T01:11:09Z。共 27 份，8,650 条。其中 23 份 DOMAIN-SET，4 份 RULE-SET。

表格按推荐调用顺序排列。文件名链接到正文，SHA-256、字节数和来源见 [manifest.json](manifest.json)。
输入包含手选项。各列依次扣除快照审查、语法或范围限制、产品筛选、重复、优先级冲突和组内合并。

| 文件 | 格式 | 输入 | 审查 | 无效或过宽 | 筛选 | 重复 | 优先级 | 合并 | 发布 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [Claude-DNS.list](ruleset/Claude-DNS.list) | domain-set | 26 | 0 | 0 | 0 | 0 | 0 | 0 | 26 |
| [Claude-Network.list](ruleset/Claude-Network.list) | rule-set | 9 | 0 | 0 | 0 | 0 | 0 | 0 | 9 |
| [AI-Domain.list](ruleset/AI-Domain.list) | domain-set | 181 | 0 | 0 | 0 | 0 | 0 | 0 | 181 |
| [AI-Network.list](ruleset/AI-Network.list) | rule-set | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 5 |
| [AI-Voice.list](ruleset/AI-Voice.list) | rule-set | 859 | 0 | 0 | 0 | 0 | 0 | 6 | 853 |
| [Academic.list](ruleset/Academic.list) | domain-set | 551 | 0 | 6 | 52 | 84 | 0 | 0 | 409 |
| [GitHub.list](ruleset/GitHub.list) | domain-set | 47 | 0 | 0 | 9 | 3 | 0 | 1 | 34 |
| [iCloud.list](ruleset/iCloud.list) | domain-set | 76 | 0 | 0 | 44 | 0 | 0 | 0 | 32 |
| [YouTube.list](ruleset/YouTube.list) | domain-set | 194 | 0 | 1 | 2 | 0 | 0 | 0 | 191 |
| [TikTok.list](ruleset/TikTok.list) | domain-set | 44 | 0 | 0 | 10 | 0 | 0 | 0 | 34 |
| [Telegram.list](ruleset/Telegram.list) | domain-set | 11 | 0 | 0 | 0 | 0 | 0 | 0 | 11 |
| [Telegram-IP.list](ruleset/Telegram-IP.list) | rule-set | 14 | 0 | 0 | 0 | 0 | 0 | 3 | 11 |
| [Discord.list](ruleset/Discord.list) | domain-set | 12 | 0 | 0 | 0 | 0 | 0 | 0 | 12 |
| [Spotify.list](ruleset/Spotify.list) | domain-set | 28 | 0 | 0 | 18 | 0 | 0 | 0 | 10 |
| [Bilibili-Intl.list](ruleset/Bilibili-Intl.list) | domain-set | 11 | 0 | 0 | 1 | 0 | 0 | 0 | 10 |
| [Bilibili.list](ruleset/Bilibili.list) | domain-set | 53 | 0 | 0 | 15 | 0 | 2 | 0 | 36 |
| [PrimeVideo.list](ruleset/PrimeVideo.list) | domain-set | 24 | 0 | 0 | 5 | 0 | 0 | 0 | 19 |
| [Amazon.list](ruleset/Amazon.list) | domain-set | 16 | 0 | 0 | 0 | 0 | 0 | 0 | 16 |
| [ByteDance-CN.list](ruleset/ByteDance-CN.list) | domain-set | 49 | 0 | 0 | 0 | 0 | 0 | 0 | 49 |
| [Apple-CN.list](ruleset/Apple-CN.list) | domain-set | 165 | 0 | 0 | 7 | 0 | 3 | 0 | 155 |
| [Apple.list](ruleset/Apple.list) | domain-set | 1669 | 0 | 1 | 1510 | 0 | 2 | 0 | 156 |
| [Google.list](ruleset/Google.list) | domain-set | 986 | 0 | 20 | 673 | 0 | 1 | 0 | 292 |
| [Microsoft.list](ruleset/Microsoft.list) | domain-set | 781 | 0 | 19 | 605 | 9 | 0 | 6 | 142 |
| [Meta.list](ruleset/Meta.list) | domain-set | 23 | 0 | 0 | 0 | 0 | 0 | 0 | 23 |
| [Media.list](ruleset/Media.list) | domain-set | 281 | 0 | 0 | 240 | 0 | 0 | 0 | 41 |
| [Cloudflare.list](ruleset/Cloudflare.list) | domain-set | 7 | 0 | 0 | 0 | 0 | 0 | 0 | 7 |
| [China-Direct.list](ruleset/China-Direct.list) | domain-set | 8633 | 411 | 23 | 381 | 0 | 82 | 1850 | 5886 |

## 首次匹配

下表列出先行组中仍可被后方父后缀覆盖的域名条数。保持左列在前。通配与地址补充需和各自域名组一起加载。

| 先行组 | 后方父组 | 条数 |
|---|---|---:|
| AI-Domain | Apple | 1 |
| AI-Domain | GitHub | 4 |
| AI-Domain | Google | 60 |
| AI-Domain | Meta | 2 |
| AI-Domain | Microsoft | 4 |
| AI-Domain | iCloud | 1 |
| Academic | China-Direct | 2 |
| Academic | Google | 76 |
| Amazon | China-Direct | 2 |
| Apple | China-Direct | 8 |
| Apple-CN | Apple | 134 |
| Bilibili | China-Direct | 10 |
| Bilibili-Intl | Bilibili | 4 |
| ByteDance-CN | China-Direct | 10 |
| Claude-DNS | Google | 1 |
| Discord | Google | 1 |
| Google | China-Direct | 4 |
| Microsoft | China-Direct | 12 |
| PrimeVideo | China-Direct | 2 |
| YouTube | China-Direct | 1 |
| YouTube | Google | 7 |
| iCloud | Apple | 16 |
| iCloud | China-Direct | 3 |

## 已通过的检查

- 所有正文非空，UTF-8、LF、末尾换行、无重复。仅允许规范域名、精确验证主机、五个限定通配和公开 CIDR。不含 DOMAIN-KEYWORD、REJECT 或本地域名。
- China-Direct 上限为 15,000 行、250,000 字节。各来源快照的 SHA-256 见 [源锁](sources/upstream.json)。
- Claude 的 26 个域名同时用于路由和 DNS。与 AI 的 181 条无相同条目、父子覆盖或验证主机冲突。
- iCloud 保留账户、云、Sequoia、Sandbox 全部 8 条基线，逐项检查 2 个后缀与 6 个精确主机。
- IP 按地址族校验整段交集，排除私网、共享地址、回环、链路本地和保留范围。两份官方地址表合并前后地址集合相同。
- 共 212 个域名正反样本，另检验 SG 全集、共享入口、双栈地址及边界。
- 国内直连表取自锁定的 geolocation-cn.list，另加唯一顶级后缀 `.cn`。前序业务保留路由优先权。若同时用于 Host，`.cn` 也会覆盖这些域名的本地 DNS 查询。

构建检查不验证终端解析、加载、实际出口或故障切换。发布后可执行 README 中的 Raw 核验命令。
