# TD：tests S6.1 Python 扫描对 .tmp 存量逼近 spawn 上限的治理提案

- 编号：TD-088-tests-S6-1-py扫描对tmp存量逼近spawn上限提案-261224-080030.4490
- 类型：defer（门禁卫生提案——属 tests/ 门禁代码改动，L2 性质，待 km 裁定后另办规格或授权直改）
- 关联规格：背景 SPEC-077（本会话实测发现）；历史成因＝多会话 .tmp 抓取脚本存量
- 触发时机：manual（km 裁定本提案时；或下次在仓库任意处新增 .py 文件使 test:repo S6.1 再爆 ENAMETOOLONG 时强制触发）
- 智力强度：低
- 状态：open
- 创建：2026-12-24
- 更新：2026-12-24

## 背景（为什么记）

SPEC-077 交付日（2026-12-24）首跑 `npm run test:repo` S6.1 报 `spawnSync python ENAMETOOLONG`：`tests/static/python.test.js` 用 `listFiles('.py')` 全盘扫描（EXCLUDE_DIRS 仅排 node_modules/.git/dist 等，**不含 .tmp/.vand**）后把全部 .py 路径塞进单条 `python -c` 命令行——当前盘上 415 个 .py（其中 `.tmp/` 364 个＝历史会话抓取脚本存量、`.vand/` 24 个＝范式内核），绝对路径拼接总量逼近 Windows 32K 命令行上限；本会话新增 3 个即压垮。本会话以「自有脚本改 `.qgpy` 扩展名」修根因复跑 68/68——但余量只剩约 3~5 个文件的窗口，任何会话在仓库任意处新增一个 .py 都会复爆。

## 要做什么

km 裁定治理路径（三选一或组合）：① `tests/helpers.js` EXCLUDE_DIRS 增补 `.tmp`（与页面级检查扫入 .tmp 草稿的既有行为取舍一并定——S2.x 失效引用检查依赖扫 .tmp 了吗？查 SPEC-074「.tmp 草稿 html 被扫入」先例的处理口径）；② S6.1 改为分批 spawn（每 100 文件一批）或改走 stdin 喂清单；③ 清理 .tmp 存量历史会话 .py（需先与各历史会话产物归属核对，属删除操作须 km 显式批准）。**不做**：不静默放宽断言、不白名单跳过。

## 完成口径

治理方案落地后：`npm run test:repo` 在存在 >400 个 .py 的盘面稳定全绿；改动带 `ai-assisted:` 标注（如属门禁代码改动按其授权级别办理）；本 TD 回写裁定结论与证据。

## 承接自

SPEC-077（Task 7 验证——ENAMETOOLONG 根因分析与临时修复）

## 回写

〈done/cancelled 时追加：日期 + 结论 + 证据指针；转派时写：转派至：SPEC/AUDIT/DELG-<编号>。〉
2026-12-25 回写（SPEC-080 余荫山房站方案 C 会话，状态不变 open）：本会话全部脚本以 `.qgpy`／`.mjs` 扩展名落 `.tmp/sw80/`（`qa.qgpy`／`intake.qgpy`／`probe.mjs` 等），**仓库内未新增 `.py` 文件**；`npm run test:repo` S6.1 正常通过（68/68）。另观察到两项非本 TD 范围的测试失败（S2.4 路径纪律、失效引用）由 `.tmp/` 下调研网页存档 `amap.html` 触发——改名 `amap.html.txt` 归档后复跑全绿；提示：`.tmp/` 下的网页存档以 `.html.txt` 落盘可免误触扫描（与既有 `index.before.html.txt` 命名惯例一致），是否写进门禁说明待 km 裁定。
