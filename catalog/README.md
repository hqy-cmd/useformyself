# Surge 服务规则库

本目录按独立服务和厂商分组。现有配置可以继续使用原路径。新配置只需引用 [ruleset](ruleset/) 内所需文件，不必再向各上游取源。

- [构建报告](REPORT.md) 给出 27 份文件的调用顺序、筛选数量和父域覆盖关系。
- [发布清单](manifest.json) 给出 UTC 构建时间、类型、条数、字节数、SHA-256 和来源。正文统一为 UTF-8、LF、每行一项。
- [源锁](sources/upstream.json) 固定每份下载的 URL 与 SHA-256。[人工核对清单](sources/curated.json) 保留域名精度与产品归属。清单中的 references 只供审阅，不参与下载。

## 接入

按 [Surge 规则集格式](https://manual.nssurge.com/rules/ruleset.html) 区分两类资源。域名表中，前导点表示根域及其子域，无点只匹配完整主机名。只有 Claude-Network、AI-Network、AI-Voice 和 Telegram-IP 使用 RULE-SET，其他文件都使用 DOMAIN-SET。

下例只演示 SG、国内直连及两份 DNS 映射的对应关系。接入前应先在私有配置中保护内网，完成解析器引导、SG 全链路与故障分支审查。线上可将所有 URL 的 main 同时替换为同一个经核验的提交 SHA。

```ini
[Proxy Group]
Claude = select, SG
AI = select, SG

[Rule]
AND,((PROTOCOL,DOH),(DOMAIN,one.one.one.one)),SG
DOMAIN-SET,https://raw.githubusercontent.com/hqy-cmd/useformyself/main/catalog/ruleset/Claude-DNS.list,Claude
RULE-SET,https://raw.githubusercontent.com/hqy-cmd/useformyself/main/catalog/ruleset/Claude-Network.list,Claude,no-resolve
DOMAIN-SET,https://raw.githubusercontent.com/hqy-cmd/useformyself/main/catalog/ruleset/AI-Domain.list,AI
RULE-SET,https://raw.githubusercontent.com/hqy-cmd/useformyself/main/catalog/ruleset/AI-Network.list,AI
AND,((PROTOCOL,UDP),(DEST-PORT,3478),(RULE-SET,https://raw.githubusercontent.com/hqy-cmd/useformyself/main/catalog/ruleset/AI-Voice.list)),AI
# 独立软件、厂商、媒体、云服务和本地解析兜底放在此处
DOMAIN-SET,https://raw.githubusercontent.com/hqy-cmd/useformyself/main/catalog/ruleset/China-Direct.list,DIRECT

[Host]
DOMAIN-SET:https://raw.githubusercontent.com/hqy-cmd/useformyself/main/catalog/ruleset/Claude-DNS.list = server:https://one.one.one.one/dns-query
DOMAIN-SET:https://raw.githubusercontent.com/hqy-cmd/useformyself/main/catalog/ruleset/China-Direct.list = server:223.5.5.5
```

Claude 与 AI 各只有 SG 一个候选。两者应绑定同一个经核验的新加坡出口，失联时连接失败。客户端还需检查加密 DNS 跟随出站、引导循环、UDP 支持和资源失效行为。[Host 映射](https://manual.nssurge.com/dns/local-dns-mapping.html) 只控制 Surge 发起的解析，代理远端解析仍需独立验证。

### 调用顺序与边界

1. Claude-DNS 复用同一个 URL，覆盖 19 项核心和 22 项历史清单的并集。Claude-Network 补充三个官方入站前缀、Cloudflare 挑战及五个 hCaptcha 主机。其他站点访问同一验证主机时也会命中。
2. AI-Domain 收录 181 项，不整站接管 Google 搜索、GitHub、X 或 Notion。AI-Network 补充 Vertex、Bedrock、WebPubSub。AI-Voice 来自 [OpenAI](https://openai.com/chatgpt-voice.json)，按 UDP 3478 使用可减少共享地址误分。只按主机无法区别同一站点内的不同路径。
3. Academic 和 YouTube 先于 Google，GitHub 先于 Microsoft。iCloud 先于 Apple-CN 和 Apple，保留账户、云、Sequoia 和 Sandbox 的八个例外。TikTok 与 ByteDance-CN 分离。Bilibili-Intl 在 Bilibili 前，PrimeVideo 在 Amazon 前。[Telegram 官方网段](https://core.telegram.org/resources/cidr.txt) 和 Telegram 域名应指向同一策略。
4. Cloudflare 只列精确管理主机。国内直连表使用 geolocation-cn.list 的常用域名和显式 `.cn` 后缀，放在业务规则后、`GEOIP,CN` 前。Google、Amazon 等先行组保留对应的 .cn 路由。若按上例复用该表，`[Host]` 也会把这些域名的本地查询交给 223.5.5.5。路由顺序和 URL 重写不能充当 DNS 排除项。

## 构建与核验

在仓库根目录使用 Python 3.9 或更新版本，只依赖标准库。

```sh
python3 catalog/scripts/build_catalog.py --refresh-upstream
python3 catalog/scripts/build_catalog.py --check
python3 -m unittest discover -s catalog/scripts -p 'test_*.py' -v

# 推送完成后再核验线上文件
python3 catalog/scripts/build_catalog.py --check --verify-raw
```

[Update catalog](../.github/workflows/update-catalog.yml) 每天 21:17 UTC（新加坡次日 05:17）运行。向 main 推送构建脚本、来源或本工作流的变更也会触发。可在 Actions 页面手动运行。刷新、离线重建校验和单元测试全部通过后，工作流只提交 `catalog/` 的实际变动。相同输入保留原构建时间。

`--refresh-upstream` 查询 MetaCubeX 的 meta 分支提交 SHA。若公共 API 限流或网络请求失败，则用 `git ls-remote` 再试。确认提交后以该 SHA 下载全部 21 份 geosite。OpenAI 语音和 Telegram 网段分别获取。

任一 geosite 下载失败时整组保留原版本，另外两源独立回退。回退使用[仓库快照](sources/snapshots/)并校验源锁中的 SHA-256。三组都无法获取、回退散列不符或构建校验失败时停止发布。快照是未经筛选的原始输入，请只订阅 [ruleset](ruleset/) 下的文件。

每份规则都须非空。条数相对上次发布减少超过 30% 时，先审查变更，确认后手动勾选 `allow_shrink` 或在刷新命令加 `--allow-shrink`。该选项只放宽降幅限制。China-Direct 仍须保留 `.cn`，覆盖 3,000 至 15,000 行且不超过 250,000 字节。[人工排除记录](sources/direct-review.json)按上游原始域名行匹配，保留 `+.` 与精确主机的区别，行号变化不影响审查结果。产品范围与样本见 [policy.py](scripts/policy.py)。

`--check` 从快照离线重建并逐字节核对正文、清单和报告，不写文件。`--verify-raw` 另行无凭据 GET 每个 main 资源，核验 HTTP 200、SHA-256 和本地字节。无参数运行会重新下载并校验全部锁定输入。`--offline` 只用仓库快照重建。可设置 `SOURCE_DATE_EPOCH` 指定构建时间。

## 数据来源与修改

域名数据取自 [MetaCubeX/meta-rules-dat](https://github.com/MetaCubeX/meta-rules-dat)，项目标注 [GPL-3.0](licenses/GPL.txt)。保留其上游 [v2fly/domain-list-community](https://github.com/v2fly/domain-list-community) 的[许可与署名](licenses/v2fly.txt)。随附许可适用于对应的上游材料。转换时只把 Meta 的 `+.` 转换为后缀，裸主机保持精确，随后筛选产品、剔除无效项、按优先级去重。完整构建代码和修改统计见本目录及报告。

人工清单依据 [Claude 网络说明](https://code.claude.com/docs/en/network-config)、[Anthropic 地址说明](https://platform.claude.com/docs/en/api/ip-addresses)、[Apple 网络说明](https://support.apple.com/en-us/101555)、[GitHub Copilot](https://docs.github.com/en/copilot/reference/copilot-allowlist-reference)、[Antigravity](https://antigravity.google/docs/business/networking/) 等公开资料和兼容性清单整理。历史兼容条目不代表每个客户端都需要访问这些域名。
