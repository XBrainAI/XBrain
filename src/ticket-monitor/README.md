# ticket-monitor · 春节子站票务监测采集系统（SPEC-068）

15 个春节家庭游子站的高铁/机票票务监测（15 站×68 条铁路路线＋13 条机票走廊）：**采集 → 快照式文件数据库 → 按子站分类票务页**，Windows 任务计划程序每日自动采集。

形态蓝本：`ai-bench-survey`（多源适配器＋清单声明件＋快照只增不改＋fetch_meta 自证＋JSONL 整合＋当日幂等多触发点）——只读参照，零改动。

## 布局

```
refresh.py          触发器（当日幂等/编排/日志/退出码 0=成功 1=全败 2=部分成功）
refresh-task.cmd    计划任务包装件（ASCII，追加写 refresh.log）
sites.json          声明件：15 站×路线×日期口径（新增路线只改此件；路线口径来源标注到各站 #transport；新增站点另需在 tools/report.py SITE_DIRS 登记一行站名→目录映射——2026-12-19 大连扩站实证缺登记致页面生成 KeyError）
tools/common.py     17 字段记录 schema＋快照落盘＋fetch_meta（sha256＋条数自证）＋缺页门＋限速＋apply_dates（参考日滚动口径）
tools/rail12306.py  12306 官方公开接口适配器（解析器 v2：全车种全席别；站码缓存/端点族回退/未开售按日历记态/限流冷却重试）
tools/flights/      机票多源适配器（registry：ctrip_lowest/qunar_touch/csair_h5，源隔离、受阻留痕）
tools/index_db.py   快照重建 data/records-all.jsonl＋同键取最新取数（窗口日期时序全量保留、参考日保留最近 3 轮）
tools/report.py     15 张 四季景点/<站>/tickets.html（车次×日期矩阵）＋门户级 四季景点/票务汇总.html（目的地选型视图）生成器
tools/coverage_audit.py  采集覆盖审计（离线·零网络）：矩阵缺口/票价解析覆盖/页内车次对照/重点车次在图性/调图改号
tests/slot_selftest.py   车次身份并轨（运行槽位）离线自测；tests/smoke_summary.js 汇总页交互冒烟（node stub DOM）
data/               （gitignore）records-all.jsonl＋INDEX-STAMP.json＋站码缓存
snapshots/          （gitignore）<源>/<YYMMDD-HHMMSS-auto>/records.json＋fetch_meta.json，只增不改
refresh.log         （gitignore）运行留痕
```

## 取数约定（AC5）

`data/records-all.jsonl` 每行＝17 字段＋`snapshot` 溯源字段。现值 = 同键
（`site, route_id, travel_date, source, service_no, seat_class`）取 `collected_at` 最大者。
2026-12-19 扩展⑧起键含 `source` 维度：机票多源同键互斥覆盖致「按源呈现」失真
（blocked 记录 service_no 为空、三源同键只余最后采集源），加源后各源独立取现值；
rail 记录 source 恒为 rail12306、行为不变；旧记录无需迁移（键为读取时内存组装）。
`state ∈ {on_sale, standby(候补), not_yet(未开售), unavailable(无票/无直达), source_blocked}`。

**日期口径（2026-12-21 扩展⑩）**：`all_dates`＝参考日＋春运窗口，由 `common.apply_dates` 统一解析进 cfg。
- 参考日＝`today + ref_offsets`（滚动连续 7 天，全在预售窗内，每日前移）：一周样本捕获隔日/星期/调图后开行车次，并提供「平日参考价」；
- 春运窗口＝`window_dates`（§11.11 基线）：超出预售期（>today+14）按日历直接记 `not_yet`、不发请求；进入预售期后自动实采；
- 页面与审计取 `INDEX-STAMP.ref_dates`（上一成功轮的口径），保证与库里数据同日期。
- **为什么不用固定校验日**：12306 对过去日期全端点 302——固定日一到期，整轮会退化成「无车」（旧实现）或整轮熔断（如实报错后）。

**索引保留策略**：春运窗口日期的记录全量保留（未开售→在售→候补→售罄的时序是本库主价值）；
参考日记录只保留每源最近 3 轮（单轮记录量随参考日扩为一周而数倍增长）。快照目录仍只增不改，需要更长历史时调大 `index_db.KEEP_RECENT_ROUNDS` 重建即可。

**解析器 v1→v2 过渡**：同一车次若同时存在 v1 行（旧席别名）与 v2 行（`extra_json` 含 `yp_shape`），取数时丢弃 v1 行；旧快照滚出保留窗口后自然清零。

**车次身份＝运行槽位（2026-12-21 扩展⑩）**：12306 在调图前后会**整体替换车次号**（实测 12-28 起 G→T、D→K、C→D/K，数字亦可变，如 G3724→T56、G696→G1586；同时刻、同始发站、同席别同票价；普速 V/Z 车不变号）——车次号不是跨日稳定键，临时号跨走廊也不唯一。页面与审计以 `common.train_slots` 识别同一车：**号延续优先**（同号归原槽位），新号按时刻就近并入当日尚无车的槽位（同始发站＋发车/到点在容差内〔(3,6)/(10,3)/(10,10)/(1,30) 分钟〕＋席别集合有交集）。并集表/矩阵一行＝一个槽位：主号优先取 G/D/C 前缀号，`alt`＝后续显示号与首见日期，页面以「12-28 起 → T56」标注；搜索按主号或后续号都能命中。

> 运行口径注：`refresh-task.cmd` 会把 stdout 追加进 `refresh.log`；直接 `python refresh.py`
> 的输出只在控制台（快照与页面照常落盘，日志缺一轮属正常——定时轮均有留痕）。

## 运行

```bash
python refresh.py            # 全量采集＋出页（单次）
python refresh.py --daily    # 计划任务语义：当日已成功则空跑
python refresh.py --force    # 无视幂等强制追采
python refresh.py --rail-only
```

## 计划任务注册（km 2026-12-18 需求原话授权）

```powershell
Register-ScheduledTask -TaskName 'siji-ticket-monitor' -Action (New-ScheduledTaskAction -Execute '<仓库根>\src\ticket-monitor\refresh-task.cmd') -Trigger @((New-ScheduledTaskTrigger -Daily -At 06:20),(New-ScheduledTaskTrigger -Daily -At 09:50),(New-ScheduledTaskTrigger -Daily -At 13:50),(New-ScheduledTaskTrigger -Daily -At 20:50)) -Settings (New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries) -Force
```

四触发点与参考件（aa 06:00 系/ai 06:10 系）错峰；当日幂等＝首成功落盘、其余空跑；`StartWhenAvailable` 错过尽快补跑。

## 采集合规（红线）

- 只读公开页 GET；零密钥零登录；每日 1 轮（4 触发点幂等）；查询间隔 ≥1.2s（现行 2.2–3.0s）；单轮网络查询 68 路线×7 参考日＝476 次（春运窗口日期超预售期按日历本地记态、不发请求）；连续 5 次网络级失败熔断本轮，单次失败先冷却 90s 重试一次。
- **限流实测（2026-12-21）**：查询间隔压到 1.7s、约 90 次后 12306 开始间歇 302 拒绝；恢复 3s 量级后正常。对策：①端点粘性（记住最近成功端点，不再每次先打一个必被 302 的端点，请求数减半）；②未开售日期不发请求；③失败冷却重试。全量轮实测 912/912 零失败（v5 路线数口径；v6 起为 816/816 个查询点、其中网络请求 476 次）。
- **路线去重（v6）**：12306 查询为走廊级结果集——同城异站/同走廊的不同 OD 返回完全相同的车次集合（如 广州南→青岛北 与 广州→青岛）。v6 移除 8 条与既有路线逐日集合完全相同的重复路线（76→68 条），每轮省 96 次查询点；新增路线前先比对既有路线的结果集。
- **不规避反爬**：拦截即记 `source_blocked`＋原因留痕（携程 432 whaleguard 先例），不轮换 UA 池、不破解签名、不代理。
- 数据全程本地落盘本地处理，不出境；`data/`/`snapshots/`/`refresh.log` 不入 git。
- 页面每轮采集后自动再生成（git 工作区会持续出现 tickets.html 改动——入库时机由 km 手动提交决定）。

## 解析保真度（如实声明）

- **走廊语义（2026-12-18 探针裁决）**：12306 leftTicket 查询返回**经停走廊级结果集**——以广州域任一车站（广州/广州东/广州南/广州白云）为出发点查询同一目的站，返回完全相同的车次全集（含区间外始发的过途车，如深圳北始发经广州南）。因此**一次查询即完整覆盖广州四站及其它区域站**；逐车真实始发站取响应 idx4（`train_org`）并在页面显式呈现，乘车点以 12306 实显为准。
- 席别与票价（**解析器 v2，2026-12-21**）：按原始响应逐段还原，**全车种（G/D/C/Z/T/K/N/V/Y…）全席别**——字段 `[34]` 逐段给真实席别码、`[39] yp_info_new` 为定长 10 字符/段（席别码 1＋票价 5〔×0.1 元〕＋余票 4），余票状态取该席别对应的余票索引字段。席别码→索引映射以 570 行响应做计数交叉验证（见 `rail12306.SEAT_CODES` 注释）：商务座 `9`、特等座 `P`、优选一等座 `D`、一等座 `M`、二等座 `O`、高级软卧 `6`、高级动卧 `A`、软卧 `4`/动卧 `F`/一等卧 `I`（共列）、硬卧 `3`/二等卧 `J`（共列）、硬座 `1`、无座 `W`。
  v1 缺陷（已修）：只认字母首段→普速/动集全部无价；商务座码误作 `P`（实为 `9`）→商务座全无价；普速席别索引错位（`[23]`=软卧、`[29]`=硬座 被标反）。
- 结构不符时降级：只取余票状态、不定价，`extra_json.yp_shape=unexpected` 留痕（审计工具可见）。
- 超预售期日期（>today+14）：按日历记 `not_yet`（不发请求）；开售日后状态迁移（在售/候补/售罄）从时序自动可复现。
- 机票：多源尽力（km 2026-12-18 实答），未采得显式呈现，不虚构。2026-12-21 深度探测结论见 SPEC-068 §5.2 T20：可达的真实接口（九元航空低价日历/航班查询）由动态令牌校验保护，非浏览器客户端与同页手工请求均「检验失败」——属「不破解签名」红线范围，无人值守采集不可行；渠道裁定见 TD-071。

## 覆盖审计（复核用）

```bash
python tools/coverage_audit.py            # 五问：矩阵缺口 / 票价解析覆盖（按车种）/ 页内车次对照 / 重点车次在图性 / 调图改号
python tools/coverage_audit.py --site 青岛 --verbose
```

只读、离线、零网络。页内车次对照把各站 `index.html#transport` 提到的车次号与监测库现值比对：未覆盖项分「参考周未开行」（站内引用的车次当前运行图不开，如已停开/改号）与「监测路线未覆盖」两类，后者才需要补路线；行程日记号（D1~D9）、航站楼（白云 T2）与公路号（G15 沈海）不计为车次。重点车次在图性按运行槽位判定（调图临时号不影响），并同时给出改号对照。

测试（均离线、零依赖；在仓库根执行）：

```bash
python -I -B src/ticket-monitor/tests/slot_selftest.py            # 车次身份并轨自测
python tools/report.py                                            # 先按库里现值生成页面
node src/ticket-monitor/tests/smoke_summary.js 四季景点/票务汇总.html  # 汇总页交互与数据面冒烟
```

冒烟断言含数据面硬指标：在售/候补席别行有价率 ≥98%（AC11，与审计同口径）、席别名合法、车次开行位图与日期数对齐、参考日无「暂无快照」行、改号标注合法、按后续显示号可搜索。
