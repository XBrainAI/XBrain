# home/src · XBrain 共享模板库（单一来源）

> 本目录是 **XBrain 所有静态子站（类型 C 多级导航）可复用 HTML 模板的全局唯一来源**。
> 2026-08-17 由 `四季景点/src` 整体提升至此处，目的是**消除各子站各自维护一份模板导致的代码冗余**，统一由这里出模板、各子站只做「复制 + 填占位符」。

---

## 1. 文件地图（单一来源）

| 文件 | 作用 | 适用场景 |
|------|------|----------|
| `site-template.html` | 攻略 / 规划型模板（8 段结构、多方案切换、营业时间复核、天气评估）；**2026-12-11 升格第 4 代基础通用模板**（SPEC-048：双读者三段式——宣传页为面·攻略折叠为层·游记压轴；基线对照＋R1–R7 修订＋规划页/完成页配置表，用法见模板头注） | 陌生 / 远 / 复杂、需**提前规划**的出行（周末家庭游、多方案亲子游） |
（2026-12-13 升格第 5 代模板（SPEC-055）——当前选型铁律见本文件"模板选型铁律"行与 site-template.html 头注；上行为第 4 代历史口径〔AUDIT-050 必改③ 订正〕）
| `site-template-baseline.html` | ⭐ **第 4 代基线模板**（SPEC-048）：自春湾 v2.0 双读者版面原样抽取的占位化基线（CSS/JS 与 v2.0 逐字一致） | 与 `site-template.html` 配套 diff——"分析驱动的修订"对照证据，勿直接建站 |
| `site-template-migration-prompt.md` | **存量 22 子站第 4 代改造执行提示词**（SPEC-049 v1）：分批清单/单站九步 SOP/备份与 km 确认删除纪律/每站验证清单 | km 发起存量子站改造时交给执行会话（粘贴或指路径） |
| `site-template-travelogue.html` | **纯记录型模板**（轻量：总览 → 实录 → 美食 → 实用信息） | 熟悉 / 去过 / 近 / 简单、事前不规划、事后记录（生活点滴、轻游记） |
| `site-template-travelogue-core.html` | ⭐ **记录核心模块（公共 · 单一来源）**：`.log-chapter` + `.food-card` 的 CSS/HTML/JS，被上述两个模板共同引用 | — |
| `compress_media.sh` | 媒体压缩器核心（ffmpeg 保质量降体积：JPEG 重编码去 EXIF / PNG / 视频 CRF 重编码；**hevc 输入强制转 H.264**（AGENTS §10 兼容性铁律，跳过收益门槛），其余仅收益 ≥`--min-saving`% 才替换原文件） | 媒体入库前的体积优化与编码合规（用法见 §10） |
| `compress_media.py` | ⭐ 上一脚本的 **Windows 服务入口**：自动定位 ffmpeg+ffprobe（`static_ffmpeg`）与 Git Bash 并透传调用，中文输出不乱码 | 本机日常用这条（用法见 §10） |
| `assets/ph1..6.svg` | 占位图（演示主图 + 缩略图切换）；预览用，正式子站须替换为真实图片 | — |
| `assets/index.svg` | 首图占位演示图（命名 `index.*` 会被自动选为主图）；正式子站用它替换成你自己的 `index.*` 或直接删掉 | — |

> 原 `四季景点/src/` 指路目录已于 **2026-09 周期性重构删除**：所有子站统一引用本目录，禁止再建本地模板副本。

> **选型铁律（2026-12-11 km 裁定采纳基线制，SPEC-048；2026-12-13 版本切换升格第 5 代，SPEC-055）**：新建攻略/规划型子站一律以第 5 代 `site-template.html` 为基线编制（家人层 V1–V9＋攻略层「餐饮安排」V10 逐餐化，SPEC-054 第 4 版定稿）；出行完成后补游记（完成页配置——游记压轴章＋印章 `has-stamp`＋已执行旗）与后续修订均沿用同模板，不得另起版式、不得重造门控；轻记录型仍走 travelogue 模板。只读对照件：`site-template-baseline.html`（v2.0 双读者源头）与 `site-template-v4.html`（第 4 代归档）——均勿直接建站。

> **三条内容硬规则（2026-12-12 固化，SPEC-053，后续所有四季景点子站任务遵循）**：① 子站主页 h1 带「属地名·」前缀（§2）；② 每个景点 / 饭店 / 酒店实体卡 ≥3 张实景图；③ 每餐位 ≥2 家候选饭店（②③ 见 §4）。口径全文见项目知识 `.vand-workspace/project-context.md` §14.16。
> **新增两条结构硬规则（2026-12-13 固化，SPEC-055）**：④ 家人层「吃什么（与手信）」节不得裁剪（§14.16.5）——旧模板的 `吃什么{{与手信}}` 可裁剪槽位收严，无美食安排才可整节删并同步删导航锚点；⑤ 攻略层餐饮块固定「餐饮安排」逐餐化结构（§14.16.6）：块名「餐饮安排」、逐餐候选一览骨架（每餐一行点行展开）、每店一卡 ≥3 图、缺图态「实景图待补（n/3）」、无馆餐餐位只留一行说明、节末「其他吃法」与核实声明。

---

## 2. 标题参数化（子站无关）

模板里凡是「站点名 / 记录章节名」这类会随子站变化的文案，已抽成两个占位令牌，**不再写死「四季景点 / 游记」**：

| 令牌 | 含义 | 四季景点取值 | 生活点滴取值 |
|------|------|--------------|--------------|
| `{{SITE_LABEL}}` | 子站显示名（页脚、移动端返回导航） | `四季景点` | `生活点滴` |
| `{{RECORD_HEADING}}` | 记录章节标题（顶部导航 + `#log` 大标题） | `游记实录` | `生活实录` |

> 其它 `{{...}}` 是内容占位符（标题、日期、同行人等），与子站无关，照常填。
> 换肤只需改 `:root` 的 `--accent / --accent2 / --hero-grad` 三处（暖金为记录默认，生活点滴可改冷色/其他色相）。

**生活点滴的标题约定（请确认）**：`{{RECORD_HEADING}}` 用「生活实录」还是「点滴实录」？模板默认按「生活实录」演示；若你偏好「点滴实录」，建记录时直接写该词即可（纯文本，无需改模板）。

**hero 大标题属地名（四季景点子站硬规则 · 2026-12-12 固化，SPEC-053）**：`site-template.html` 的 hero 主标题占位为 `{{属地名}}·{{主标题}}<span>{{强调段}}</span>`（`<span>` 强调段样式不变）。

- **取法**：`{{属地名}}` 取门户 `四季景点/index.html` 里该站 `SITES[].title` 的「·」前缀，与门户逐字一致——门户 `潮汕·错峰过年七日候选` → h1 `潮汕·两站舒缓线`。
- **门户标题取不到属地名时**：标题无「·」、或前缀是方案名（`滇线合并`）→ 取该条目 `region` 或站名中的地名（先例：香港、吕田、河源、滇线），并在所属规格留痕。
- **例外**：站点无单一属地（先例：`家庭邮轮·三母港候选航线`）→ 删去 `{{属地名}}·` 只留主题短语，留痕说明。h1 已合规的站不动。
- **纯游记型**：`site-template-travelogue.html` 与生活点滴共用，h1 占位不带属地名；四季景点站点套用时同样按本条补。

---

## 3. 引用规则（各子站如何复用，避免冗余）

1. **单一来源**：模板只存在于 `home/src/`。任何子站**不要**再在自家目录里放一份 `site-template*.html` 副本。
2. **新建一条记录**（以纯记录型为例）：
   - 复制 `home/src/site-template-travelogue.html` → `<子站>/<记录目录>/index.html`
     - 例：`四季景点/老表大岗周末家庭游/index.html` 或 `生活点滴/2026/0816/index.html`
   - 把 `home/src/assets/ph*.svg` 换成该记录的真实图片（主图命名 `index.*` 放画廊首位，不命名也会自动取第一张），图片与 `index.html` 同目录。
   - 填占位符：先填 `{{SITE_LABEL}}` / `{{RECORD_HEADING}}`（按上表映射），再填其余 `{{...}}`。
   - 顶部导航首条为 `← 返回`（链接到子站首页 `../index.html`）。
3. **记录核心模块绝不本地另写**：`.log-chapter` / `.food-card` 的源码来自 `site-template-travelogue-core.html`（COPY BLOCK 三段约定）。要改样式/结构，**改这里（`home/src` 的核心文件），再重新复制 COPY BLOCK 到用到的模板**，禁止在各子站本地漂移一份。
4. **改模板要回流**：在子站实践时发现模板需要增强，请改 `home/src` 的源文件，再重新复制到受影响的子站页面，保持单一来源。
5. **自动化填充（可选）**：`home/src/gen_travelogue.py` 是「复制模板 + 填占位符」的自动化实现——读取 `home/src/site-template-travelogue.html`，读懂 `<记录目录>/README.MD` 的 `## 实录` 分段与日期/简介，扫描该目录真实媒体（按文件名时间戳自然归章），产出静态 `index.html`。用法：`python home/src/gen_travelogue.py <YYYY>/MMDD`（在 `home/` 下运行）。**产物仍是静态 HTML（非运行时动态），与手动复制模板填占位符完全等价**；手动方式同样有效，按团队习惯选。
   - **README 是「叙事底稿 / 组织线索」，不是页面内容源**：`## 简介` 内若夹带 ```` ```markdown ```` 围栏长文（如某篇背景文章），生成器**剥离**该围栏块、不当作页面内容显示（绝不「开篇照搬」原样 markdown）。该素材若要呈现，由作者按模板「美食 & 随手发现」卡片手工组织。
   - **章节切割规则（对齐 四季景点 AGENTS.md §14.5 / §14.6）**：`.log-chapter` 的时间锚点来自 README 的 `### HH:MM 标题`（作者裁剪好的时间窗 + 标题 + 叙述）；每个媒体文件按**自身文件名时间戳**归入最近的锚点章——即「按 readme.md 与图片/视频文件的时间共同切割」。§14.6.2 R5：无真实素材支撑且非显式文本章的章节不产出。

### COPY BLOCK 三段约定（记录核心模块）
| 段 | 内容 | 粘贴到 |
|----|------|--------|
| `COPY BLOCK 1/3` | `.log-chapter` / `.food-card` 家族 CSS | 目标模板 `<style>` 内任意位置 |
| `COPY BLOCK 2/3` | `#log` + `#food` 两个 section 的 HTML 骨架 | 目标模板 `<body>`（攻略型放在「行程方案」之后） |
| `COPY BLOCK 3/3` | 入场动画选择器扩展（把 `.log-chapter, .food-card` 并入已有 reveal 选择器） | 目标模板已有 `<script>` 的 reveal 选择器 |

---

## 4. 配图组件通用规则：首图自动解析（index.* 优先，缺失回退）

两个模板的 `.media-block` / `.culture-card` / `.timeline-content` 共用同一套画廊逻辑：

- **数据源是画廊**：每个需要图片的卡片，把该卡片对应的「图片文件夹里的全部图片」列进 `.media-gallery`（含 `index.*` 若有）。
- **首图自动选**：JS 加载时自动解析主图（`.media-cover`）——
  - 画廊中**命名 `index.*` 的图优先作主图**（index.jpg / index.png / INDEX.webp 都认）；
  - 若**漏命名 `index.*`**，回退为画廊第一张——兼容缺失，不会空白。
- **当前封面高亮**：当前封面在缩略图条里保持可见并高亮（`is-cover`，不隐藏）；点击任意缩略图即切换为主图。
- **单图场景**：画廊只有一张图时，缩略图条自动隐藏，仅显示主图。
- **切换不丢首图**：`index.*` 缺失时仍按第一张稳定展示。
- **实体卡图量（四季景点子站硬规则 · 2026-12-12 固化）**：每个景点 / 饭店 / 酒店实体卡 ≥3 张**不同**图片文件——封面与缩略图共用同一文件只计 1 张（模板样例卡即此口径）。图源、豁免与查不到图源时的处置见项目知识 §14.16.2；每餐位 ≥2 家候选饭店见 §14.16.3。

> 直接改 HTML 里 `<img class="media-cover">` 的 `src` **不会**生效——首图由 JS 从画廊推导。要定首图，请在画廊里正确命名 `index.*` 或调整顺序。

---

## 5. 子站类型与模板选型速查

| 子站 | 类型 | 用哪个模板 | 参与根 build | 入门 href |
|------|------|-----------|--------------|-----------|
| 四季景点 | C（多级导航） | 攻略型 / 纯记录型皆可 | 否 | `./四季景点/index.html` |
| 生活点滴 | C（多级导航·vlog 轻量变体） | 纯记录型（标题映射见 §2） | 否 | `./生活点滴/index.html` |

> 两子站共用 `home/src` 的同一套模板，仅靠 `{{SITE_LABEL}}` / `{{RECORD_HEADING}}` 与 `--accent` 换肤区分，无代码冗余。

---

## 6. 预览

- 攻略型：`home/src/site-template.html`（图片指向 `home/src/assets/ph*.svg`）
- 纯记录型：`home/src/site-template-travelogue.html`（同一组占位图）
- 记录核心模块独立预览：`home/src/site-template-travelogue-core.html`

---

## 7. 深色主题文字对比度硬规则（防回归）

> 提炼自 2026-08-18 三轮"文字看不见"修复。以下规则对**所有深色主题 HTML 页面**强制执行。

### 7.1 CSS 变量声明行尾必须有分号

- `:root` 块内**每个变量声明行尾必须有 `;`**。
- **曾因 `--hero-grad` 行漏 `;`**，CSS 解析器把下一行 `--text: #ffffff;` 当作 `--hero-grad` 值的一部分吞掉 → `--text` 未定义 → `color: var(--text)` 回退到浏览器默认**黑色** → 全页文字在深色背景上完全不可见。
- 生成器（`gen_travelogue.py`）做字符串替换换肤时，**替换值必须保留结尾 `;`**（曾因 `HERO_GRAD` 常量漏 `;` 导致此 bug）。
- 校验方法：读生成文件的 `:root` 块，逐行确认不以 `;` / `}` 结尾的行（注释行除外）。

### 7.2 文字颜色用不透明 hex，禁止 rgba 透明度

- `--text` / `--text-dim` / `--text-hint` **必须用不透明 hex**（如 `#ffffff`、`#f0f3f8`），**禁止 `rgba(...,0.X)`** 透明度写法。
- 半透明文字（如 `rgba(232,236,244,0.62)`）在深色背景上视觉等同"深色文字"，用户报"看不见"。
- 当前正确值：`--text: #ffffff` / `--text-dim: #f0f3f8` / `--text-hint: #c8d0dc`。

### 7.3 正文段落用 `var(--text)`，不用 `var(--text-dim)`

- 以下选择器的 `color` **必须用 `var(--text)`（全亮）**，不得降级为 `var(--text-dim)`：
  `.section-desc` / `.log-chapter p` / `.food-card p` / `.tips-box li` / `.info-card p, .info-card li` / `.hero-quick span`
- `var(--text-dim)` 仅用于**非正文次要标注**：`footer` / `.log-video-cap` / `.media-caption` 等。

---

## 8. 媒体画廊功能规范（模板 JS 已内置）

> 纯记录型 / 攻略型模板的 `.media-block` 组件已内置以下 5 项功能，由 JS 动态注入，生成器无需改 HTML。

| 功能 | 说明 |
|------|------|
| 首图自动解析 | 画廊中命名 `index.*` 的图优先作主图；缺失回退第一张 |
| **图片名称标题** | 主图上方动态插入 `.media-caption`，绑定 `thumb.alt`（取自文件名中文主题），每次切换同步更新 |
| **左右切换** | 多图时动态创建 `.media-nav-btn` 圆形箭头（prev/next）覆盖在主图两侧；支持**点击**、**键盘 ← →**、**触摸滑动**（横向 >45px）三种方式循环切换 |
| 竖屏自适应 | `syncOrient()` 按图片真实方向给容器加 `.img-portrait` 类，避免裁切 |
| **全屏灯箱** | 点击主图、缩略图或视频本体弹出全屏查看（`#lightboxMask` 遮罩层）；箭头、键盘 ← →、横滑 >45px 循环切换，Esc 或点遮罩空白关闭；同一张卡片内的图与视频合并去重、从点击的那张开始看。宿主：`.media-block`、`.culture-card`、`.timeline-content`、`.log-chapter`、`.food-card` |

**媒体显示规则**（三个模板文件 `site-template.html`、`site-template-travelogue.html`、`site-template-travelogue-core.html` 均已内置，规则出处见项目知识 §14.11–§14.13）：

- 主图容器 `.media-cover` 不设固定比例，图片完整显示（`object-fit: contain`，最高 `82vh`），横图竖图都不裁切；卡片高度随图片比例变化。
- 使用 `.info-grid`、`.spots-grid`、`.culture-grid` 的页面，网格直接子项统一 `min-width: 0`，防止缩略图条把卡片撑出视口。
- 缩略图条里的当前主图保持可见并高亮（`.is-cover`），不隐藏；画廊只有一张图时整条隐藏。

**生成器责任**：确保每个 `<img>` 的 `alt` 属性包含有意义的中文场景描述（从文件名提取主题词），因为该 `alt` 会作为大图标题显示。`gen_travelogue.py` 的 `humanize()` 函数已自动从文件名剥离时间戳/地点前缀，提取主题词作为 `alt`。

---

## 9. 人文背景（文化卡片 · `#culture`）生成规范

> 提炼自 2026-08-18「泮溪酒家人文历史长文」上页需求。README `## 简介` 内夹带的 ```` ```markdown ```` 围栏长文（人文历史、背景故事等），**不进「行程总览」（绝不开篇照搬）**，而是被重组为独立的「人文背景」叙事 section，与图片有机成整体。由 `gen_travelogue.py` 的 `build_culture_section()` 自动产出。

### 9.1 触发条件与插入位置

- **触发**：`read_readme()` 解析 `## 简介`，若其中存在 ```` ```markdown ```` 围栏块，则其内容作为 `background_md` 提取出来（同时该围栏块**从 `intro` 开场白中剥离**，不当作页面正文）。
- **无围栏长文** → `background_md` 为空 → **不产出 `#culture` section**（页面保持 总览→实录→美食→实用信息 四段）。
- **插入位置**：`fill()` 把整段 `#culture` HTML 插在 `#log` 与 `#food` 之间；并自动在**顶部导航（桌面 + 移动端）**追加 `<a href="#culture">人文背景</a>` 链接（位于 `#food` 之前）。
- 该 section 自带 `.section-backtop`「返回顶部」链接，符合 §13 页内锚点规范。

### 9.2 重组规则（非整段照搬）

| 规则 | 行为 |
|------|------|
| 按 `##` 拆卡 | 围栏长文内的每个 `## 标题` → 一张 `.culture-card`（序号徽章 `.num` + 标题 + 叙述 + 配图），叙述经 `_md_to_html` 转换 |
| 段数 > 4 合并 | 若 `##` 段数超过 4，自动合并：首段保留独立，其余两两合并（标题取两节主语「甲 · 乙」），控制卡片总数 ≤ 4 |
| H1 取小标题 | 围栏块首行 `# 标题` 拆出 `：` 前半作 `short_title`（如「一盅两件话泮溪」）；整行 H1 作为 `section-desc` 副标展示 |
| 📌 小知识 | 以 `📌 *小知识` 开头的块提取为 `.tips-box`（标题 `📌 {short_title}小知识` + 无序列表） |
| 配图关键词匹配 | 从 `short_title` 抽中文词（≥2 字）作为关键词；媒体池文件名**含任一关键词**的图片被挑出，依次配给各卡（每卡一张，超出不配） |
| 行内/列表 | `**bold**` → `<strong>`（`.culture-card strong` 用 `--accent2` 高亮）；`- ` 行 → `<ul>/<li>`；`---` 分隔线跳过 |
| 桌面双列 | 有图的卡加 `.has-img`，`@media (min-width:768px)` 下 `1.3fr 1fr` 双列图文并排；移动端单列（图在文下） |

### 9.3 生成器正则陷阱（防回归）

- 剥离 H1 必须用 `r'^#[^#].+$'`（只匹配 **一个** `#` 的 H1，**不**匹配 `##` H2）。
- 曾误写为 `r'^#.+$'` → 同时删掉所有 `##` 标题 → `build_culture_section` 解析不到任何段 → 返回空 → 页面无 `#culture` section。**这是"明明有长文却不出卡片"的头号原因**。
- 模板 CSS 注释（`site-template-travelogue.html` 人文背景段）与本节同源，改生成逻辑时两处同步。

### 9.4 验证清单（发布前必过）

- [ ] 含 ```` ```markdown ```` 围栏长文的记录页，重新生成后**出现 `#culture` section** 且 nav 含「人文背景」链接。
- [ ] 卡片数 ≤ 4（超 4 段已合并）；📌 块变为 `.tips-box` 而非散落正文。
- [ ] 每张卡正文用 `var(--text)` 全亮可读；`**bold**` 高亮生效；`-` 列表渲染正常。
- [ ] 配图关键词命中的图片正确带入对应卡；桌面端双列、移动端单列无溢出。
- [ ] 围栏长文**未**出现在「行程总览 / 开场白」中（无开篇照搬）。
- [ ] 生成 HTML 经 `node --check`（内嵌 JS）通过；`<div>` / `<section>` 配平。

---

## 10. 媒体压缩服务（compress_media，上传媒体入库前必跑）

> 目标：**最大限度保质量的前提下减小媒体体积**，且输出恒满足仓库入库铁律（AGENTS §10：视频 H.264+faststart）。`compress_media.sh` 为核心算法（bash+ffmpeg），`compress_media.py` 为本机 Windows 服务入口（自动定位依赖并透传调用，参数完全一致）。

### 10.1 用法（在 `home/` 根目录执行）

```powershell
# 预览（不写任何文件，先看收益）
python src/compress_media.py --dry-run 生活点滴/2026/0920

# 实际压缩（按相对路径备份原件到仓库外目录，强烈建议）
python src/compress_media.py --backup-dir ..\_media_bak 生活点滴/2026/0920

# 只压图片 / 只压视频；图片转 WebP 求极致体积
python src/compress_media.py --image-only 四季景点/某游
python src/compress_media.py --video-only --webp .
```

全部参数（`--preset`/`--jpeg-quality`/`--crf-h264`/`--crf-hevc`/`--min-saving`/`--min-size`/`--keep-exif` 等）见 `compress_media.sh` 头部注释：`python src/compress_media.py --help`。

### 10.2 默认策略（保质量优先）

| 素材 | 处理 | 默认 |
|------|------|------|
| jpg/jpeg | 重编码 JPEG + 去 EXIF 元数据 | `-q:v 3`（≈质量 85） |
| png | 重编码 PNG；**含透明通道的自动跳过**（防丢 alpha） | compression_level 9 |
| h264 视频 | libx264 CRF20 重编码（yuv420p），音轨 aac/mp3 直接 copy | preset slow |
| hevc 视频 | **强制转 libx264 CRF20（yuv420p）**——HEVC 在 Chrome/安卓不可播，属入库铁律（AGENTS §10）；体积可能不降反升，**跳过收益门槛一律替换**（2026-09-20 修复，原误转 libx265 仍被媒体守卫拦截） | preset slow |
| 其他编码 | 统一转 H.264 CRF20 → 满足入库铁律 | mp4/mov 加 +faststart |

**安全阀**：只有比原文件小 ≥`--min-saving`%（默认 5）才替换原文件，否则保留；<`--min-size` KB（默认 200）的图片直接跳过；`--backup-dir` 替换前按相对路径镜像备份原件。**例外**：hevc 输入强制替换，不看收益门槛——目标是「能播」而非「更小」。

### 10.3 依赖与环境（一次性）

- 本机 PATH 无 ffmpeg/ffprobe。服务入口按 **环境变量 `FFMPEG`/`FFPROBE` → `static_ffmpeg`（推荐，含双二进制）→ `imageio_ffmpeg`（仅 ffmpeg，缺 ffprobe 时拒绝执行）** 顺序自动定位，并自动寻找 Git Bash（显式排除 WindowsApps 下的 WSL 存根）。
- 首次安装（系统 Python 3.10 `C:/Users/km/AppData/Local/Programs/Python/Python310/python.exe`）：
  `pip install static-ffmpeg`（2026-09-20 已装 v3.0，ffmpeg/ffprobe 8.0.1 静态二进制）。
- `compress_media.sh` 启动时强校验 ffprobe——**缺失即退出**：缺失会导致 `probe_audio` 返回空而走 `-an` 静默丢音轨（融合时加固的防回归点）。

### 10.4 边界与职责

- **HEIC 不在本服务范围**（iPhone 直出）：先按 AGENTS §8.3 用 `pillow-heif` 转 jpg（原档留底），再对 jpg 跑压缩。
- **输出即合规**：mp4 输出恒为 H.264+yuv420p+faststart 且音轨保留，天然通过 pre-commit 媒体守卫与 S7 编码守卫；但**不负责** 100MB 上限裁切（超大视频请先剪裁）。
- **不入库**：`--backup-dir` 建议放仓库外（如 `..\_media_bak`），避免备份被 find 二次扫描与误提交。
- **范围**：`.jpg/.jpeg/.png/.mp4/.mov/.mkv/.avi/.webm/.m4v`；递归处理目标目录下全部匹配文件。

### 10.5 验证记录（2026-09-20，隔离临时目录实测）

- dry-run：三素材（近无损 4K JPEG 408.7K / 零压缩 PNG 6.0M / mpeg4+aac 8.2M）预估省 14%/96%/71%，原文件字节级未动（418486 不变），退出码 0。
- 实压 + `--backup-dir`：合计 14.5M → 2.9M（省 80%）；备份件尺寸与原文件逐字一致。
- 产物核验：`ffprobe` 输出 `h264, yuv420p` + `aac`（音轨在）；moov 位于文件头部（faststart 成立）。
- 中文输出经入口接管 UTF-8→GBK 转发，PowerShell 5 下无乱码。
- **hevc 强制转 H.264 修复复验**（2026-09-20，西樵山游记真实 HEVC 素材 0.30MB）：实跑后输出 `h264, yuv420p` + moov@head，体积 0.30MB → 0.61MB（变大的情况下仍强制替换，收益门槛正确绕过），HEVC 原件进入 `--backup-dir`。修复动机：hevc 分支原为 libx265（hvc1 tag），被 pre-commit 媒体守卫（`tests/hooks/scan-media.js`）拒绝，与 AGENTS §10 矛盾。
