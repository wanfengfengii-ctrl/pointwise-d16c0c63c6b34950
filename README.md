# 双绘台壁画讲义服务

社区壁画馆用同一张整数网格底图组织两台示范。助教确认描线或讲解标记，值班员按两边指定进度签出固定讲义，学员用讲义上的原号复做并查阅示范来源。

## 本地运行

需要 Python 3.11，依赖均来自标准库。在项目根目录运行以下命令。

```sh
python3 -B -m lesson.service --db mural.sqlite3 --port 8000
```

服务监听 `127.0.0.1`。保持相同的 `--db` 路径重开即可继续使用原课次、确认、回执和讲义。标准回归与工作日演示分别运行以下命令。演示在临时目录开库，通过真实 HTTP 依次演示确认、乱序交件、重开补件、旧件复领和新单签发。

```sh
python3 -B check_project.py
python3 -B demo.py
```

## JSON HTTP 接口

POST 请求使用 `Content-Type: application/json`，GET 查询参数按 URL 编码。成功统一返回 200。标识使用 1 至 64 个 ASCII 字母、数字、句点、下划线或连字符，首字符为字母或数字。原号保留字符串 `"0"`，空选使用整数 `0`。

### 开课与确认

`POST /lessons` 接收以下配置。`width`、`height` 是网格点数，横坐标的范围是 `0` 到 `width-1`，纵坐标同理。分区边界 `[左, 上, 右, 下]` 两端包含。同课次配置比较包括分区内容、分区声明顺序和左右台顺序。成功返回 `lesson`、`desks`、`layout` 和 `layout_id`。

```json
{"lesson":"wall-class","desks":["A","B"],"layout":{"width":6,"height":6,"zones":[{"id":"leaves","bounds":[0,0,3,3]}]}}
```

`POST /marks` 接收本笔正文和可选的对台正式引用。`line` 有至少两个网格点；`note` 有一个网格点和非空 `text`。描线也可以附 `text`。确认结果包含 `identity`、`sequence`、`stroke`、`reference`、`confirmation_id`。台内序号从 1 开始。同号同参复领原确认。省略 `reference` 或传 `null` 都表示独立确认。正式引用由本笔提交明确选择，其目标须已在同课对台确认。

```json
{"lesson":"wall-class","desk":"B","original":"B3","stroke":{"kind":"note","points":[[3,2]],"text":"沿叶脉收笔"},"reference":{"lesson":"wall-class","desk":"A","original":"A2"}}
```

`GET /marks?lesson=wall-class&desk=B&original=B3` 按完整身份预览正式原文和确认凭据。预览只读。

### 交件与实收

`GET /deliveries?lesson=wall-class&desk=B&original=B3` 导出 `version`、`identity`、`sequence`、`stroke` 和 `reference`。Version 1 交件明确携带 `reference` 字段，`null` 表示独立确认。把这个 JSON 对象直接提交到 `POST /receipts`，得到 `identity`、`sequence` 和 `receipt_id`。收件接口用于提交课堂导出的受信件，按固定课次、身份、网格和载体结构验收。各件可乱序到达，引用目标可在途。各台可以独立使用同一字符串原号。重复同件复领首收回执，原号异文和同台序位争用拒收。

### 定格与原号查领

`POST /handouts` 接收课次、定格号和两个原选点。

```json
{"lesson":"wall-class","handout":"intro","selected":{"left":"A1","right":"B3"}}
```

每侧接受本课本台的原号简写、完整 `{ "lesson": "wall-class", "desk": "A", "original": "A1" }` 身份或整数 `0`。完整身份与同台同原号的简写等价。带有异课或异台限定的选点拒绝。原号简写在当前课次对应绘台内查找，未到的原件可以待齐。

从两个选点起，定格逐位核查所需实收件，并沿每笔正式引用扩张对台所需前缀。前缀闭合且齐件后签成，末号等于实际范围。需要的选点、前缀任一序位或引用目标尚未实收时返回 `status: "pending"`、`lesson`、`handout` 和 `selected`。待齐后按原号及原参 POST 续办。签成返回 `status: "issued"`，并附 `issue_id`、`ends`、`plates`、`legend`、`origins`。图版按左右台排列，台内按实际确认序位排列。图例附固定底图、分区、底图识别号和两个末号。各条出处含侧别、序位与真实课次、台、原号。`GET /handouts?lesson=wall-class&handout=intro` 查领同一个状态或固定件。签成后同参 POST 也返回原件。新进度使用新定格号。

请求错误形如 `{"error":{"code":"selection_conflict","message":"…"}}`。输入、引用或作用域不合法返回 400；课次、按号查找的正式原件或定格号不存在返回 404；同号异参和实收冲突返回 409。请求体超过 1 MiB 返回 413，媒体类型不符返回 415，数据库繁忙时可用原号原参重投 503 的请求。被拒绝的业务请求不留新确认、回执或定格结果。

## 工作日样例

课次 `wall-class` 中，先确认 A1、B1、B2、引用 B2 的 A2、引用 A2 的 B3，再确认 A3、A4。先交 A1、B1、B2、B3、A3，值班员选 A1/B3 时待齐。重开后只补 A2，即签出 A1、A2 和 B1、B2、B3。A3 已到而在范围之外，A4 此时仍在途。后来实收 A4 并重开后，旧讲义仍可按 `intro` 复领，另用 `later` 选 A4/B3 可签更晚的进度。
