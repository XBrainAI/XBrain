# ticket-monitor · 春节子站票务监测采集系统（SPEC-068）

15 个春节家庭游子站的高铁/机票票务监测：**采集 → 快照式文件数据库 → 按子站分类票务页**，Windows 任务计划程序每日自动采集。

形态蓝本：`ai-bench-survey`（多源适配器＋清单声明件＋快照只增不改＋fetch_meta 自证＋JSONL 整合＋当日幂等多触发点）——只读参照，零改动。

## 布局

```
refresh.py          触发器（当日幂等/编排/日志/退出码 0=成功 1=全败 2=部分成功）
refresh-task.cmd    计划任务包装件（ASCII，追加写 refresh.log）
sites.json          声明件：15 站×路线×监测日期（新增路线只改此件；路线口径来源标注到各站 #transport；新增站点另需在 tools/report.py SITE_DIRS 登记一行站名→目录映射——2026-12-19 大连扩站实证缺登记致页面生成 KeyError）
tools/common.py     17 字段记录 schema＋快照落盘＋fetch_meta（sha256＋条数自证）＋缺页门＋限速
tools/rail12306.py  12306 官方公开接口适配器（站码缓存/query 端点族回退/未开售如实记态）
tools/flights/      机票多源适配器（registry：ctrip_lowest/qunar_touch/csair_h5，源隔离、受阻留痕）
tools/index_db.py   快照全量重建 data/records-all.jsonl＋同键取最新取数
tools/report.py     13 张 四季景点/<站>/tickets.html ＋门户级 四季景点/票务汇总.html（静态总览矩阵＋全维度明细·表头排序·出发/目的站筛选·广州往返快捷·车次级展开）生成器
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

- 只读公开页 GET；零密钥零登录；每日 1 轮（4 触发点幂等）；查询间隔 ≥1.2s；连续 5 次网络级失败熔断本轮。
- **不规避反爬**：拦截即记 `source_blocked`＋原因留痕（携程 432 whaleguard 先例），不轮换 UA 池、不破解签名、不代理。
- 数据全程本地落盘本地处理，不出境；`data/`/`snapshots/`/`refresh.log` 不入 git。
- 页面每轮采集后自动再生成（git 工作区会持续出现 tickets.html 改动——入库时机由 km 手动提交决定）。

## 解析保真度（如实声明）

- **走廊语义（2026-12-18 探针裁决）**：12306 leftTicket 查询返回**经停走廊级结果集**——以广州域任一车站（广州/广州东/广州南/广州白云）为出发点查询同一目的站，返回完全相同的车次全集（含区间外始发的过途车，如深圳北始发经广州南）。因此**一次查询即完整覆盖广州四站及其它区域站**；逐车真实始发站取响应 idx4（`train_org`）并在页面显式呈现，乘车点以 12306 实显为准。
- 席别余票状态：全席别可采（商务/一等/二等/软卧/硬卧/动卧/硬座·无座），索引经 2026-12-18 真实响应探针校验。
- 票价：G/D 车取价格串一等（M）/二等（O）字母段（×1000 编码，与余票计数交叉验证一致）；普速车（Z/T/K/V）价格串为纯数字段、暂不解析——余票状态照常采集、完整价格串留 `extra_json.raw_price_str` 供人工/后续迭代解析。
- 超预售期日期（>today+14）：单端点试探，被拒即记 `not_yet`；开售日后状态迁移（在售/候补/售罄）从时序自动可复现。
- 机票：多源尽力（km 2026-12-18 实答），首轮源可达性实测结论落 SPEC-068 §5.2；未采得显式呈现，不虚构。
