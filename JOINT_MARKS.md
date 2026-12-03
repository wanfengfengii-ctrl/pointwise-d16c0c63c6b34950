# 接缝合笔的办理约定

绘台保存两个台位的确认。印务用独立的课次库，按原方式登记同一课次配置。已导出的交件可在绘台停机时提交印务。普通请求和正文格式沿用 README.md。

## 登记、认可和查询

向 `POST /joint-marks` 提交 `lesson`、`joint`、`left`、`right` 登记。`joint` 是本课合笔号。`left` 和 `right` 是开课时对应台位的原号，分别按本台身份判定。登记时两原号均须尚无正式确认。登记本身供两台查找，普通确认从首认前仍可使用两号。同一课只登记一组，同参重投可查回原登记。

```json
{"lesson":"seam-class","joint":"seam-1","left":"A1","right":"B1"}
```

两台分别向同一入口提交 `lesson`、`joint`、`left`、`right`、`desk`、`stroke` 认可各自正文。`desk` 为本课台号，`stroke` 使用普通笔正文格式。以下为左台 A 和右台 B 分别提交的请求体。

```json
{"lesson":"seam-class","joint":"seam-1","left":"A1","right":"B1","desk":"A","stroke":{"kind":"line","points":[[0,2],[2,2]]}}
```

```json
{"lesson":"seam-class","joint":"seam-1","left":"A1","right":"B1","desk":"B","stroke":{"kind":"line","points":[[2,2],[4,2]]}}
```

`GET /joint-marks?lesson=seam-class&joint=seam-1` 显示登记原号、已认可台和是否成组。未成组时 `status` 为 `pending`，成组后为 `formed`。成功登记和认可返回 200。每台同参重投取得本台成功认可的原执，组的后续进度从 GET 查询。成组前 `/marks` 和 `/deliveries` 只认当时已有的正式笔。成组后，普通确认请求占用组员原号返回 409，即使正文相同。未成组时其他原号照常领正式序位，成组笔按正式成立时的位置排在它们之后。

## 交收和定格

成组的两半分别按原身份从 `GET /deliveries` 领取。将每份完整响应独立提交给 `POST /receipts`。组员交件须能证明这两份原件来自同一次成组。可以先交任一侧，首收回执沿用原接口。同一件复领原首收。两份原号对应却来自不同组合，或已收一半后尝试用普通同号件充作它的伴件，均按串组冲突拒收。若普通同号件先已实收，之后的冲突交件也须保住先前的首收。异课的普通有效件归它自己的已登记课次。

原 `POST /handouts` 的选点及读回方式沿用。只有所需的正式前缀、明确引用及合笔两半全部实收，才可签发。未齐仍以原 200 `pending` 响应待齐。成组两笔各保留在实际台序中，在签件的 `joint_steps` 同列为一个复做步骤。该步骤以 `joint` 标识，`members` 列两份原件，各带与实收一致的 `identity` 和 `receipt_id`。用原选点续办或按原号查领时，已签结果固定。旧普通交件和无需合笔的签件沿用原响应。

## 值班样例

示例课 `seam-class` 使用 `demo.lesson_input` 的网格，A、B 对应左右。先在右台确认普通 B0，再登记 `seam-1` 并由左台认可。在右台认可前，查看 A1 没有正式笔，左台普通 A2 可获左台序位 1。两台认可齐备后左台为 A2、A1，右台为 B0、B1。在独立印务库先实收 A2 和 A1，以 A1/0 发起定格，得到待齐。普通同号 B1 不能补齐。在正确 B1 已到但 B0 在途时仍待齐。补收 B0 后，原参续办签至 A1/B1，图版左右分别为 A2、A1 和 B0、B1。共同步骤的两份首收分别来自 A1、B1。若用位于 A1 之后的普通左笔作选点，同样须核齐该组。重开印务库再查，已签的原件和两份实收出处可复领。

用另一节同配置的课复演占号竞争。左台先认可，随后普通确认 B1，最后右台认可。首认保留两号的口径会拒绝普通 B1，随后可以成组。成组时取号的口径会受理普通 B1，随后整组无法成立，A1 也没有成为正式组员。两种口径均可用原参取回左台已成功的认可首执。

## 本地交付

`python3 -B joint_fixture.py` 运行正常双库对照，绘台关停后再分件送达并重开印务。`python3 -B check_project.py` 和 `python3 -B demo.py` 继续运行原回归和原工作日演示。完成合笔功能时，让 `.pointwise-runtime.json` 的核验和演示分别断言和展示合笔业务，核验同时保留原回归。清单的核验和演示使用 argv 数组，`start` 接收其原有主机与端口占位参数，就绪路径为 `/health`。

## 本工程实现口径

- 全馆统一占号口径为 `reserve_first_ack`（首认即保留 `left`、`right` 两个原号；首认后至成组前，普通 `/marks` 占用任一组员原号返回 409 `joint_conflict`，成组后对组员原号的普通确认即使正文相同也返回 409）。该口径随 `GET /joint-marks` 响应的 `occupancy` 字段公布；服务启动可用 `--joint-policy claim_at_formation` 切换为“成组时取号”的对照口径（普通确认可先占组员号，第二台认可时整组失格返回 409 `joint_disqualified`，本次第二认可回滚、首认仍可原参复领）。`joint_fixture.py` 在两节同配置课上分别用真实 HTTP 复演两种口径。
- `POST /joint-marks` 登记成功与 `GET /joint-marks` 返回同一视图：`lesson`、`joint`、`left`、`right`、`desks`、`occupancy`、`status`（`pending`/`formed`）、`acknowledged`（按开课台序）、`acks`（每台 `ack_id`、`identity`、`stroke`）；成组后另附 `members`（含 `sequence`、`confirmation_id`）。认可成功返回本台原执 `{ack_id, lesson, joint, desk, identity, stroke}`，同参重投逐字返回；异参或异正文返 409。
- 成组两半在 `confirmed_marks` 中各为正式笔，台内序位取正式成立时刻的 `MAX(sequence)+1`，排在此前其他普通笔之后；两笔携带同一 `joint` 绑定。`GET /deliveries` 的 Version 1 响应在原五字段外增加可选 `joint`：`{"joint": <合笔号>, "members": [<左台身份>, <右台身份>]}`，普通件为 `null`。该绑定随完整交件进入独立印务库，是同组来源证明。
- `/receipts` 据绑定做串组校验：首半实收即为两个组员槽位登记认领；之后普通同号件充伴返 409 `joint_cross_group`；普通同号件先实收时，后到的合笔交件返 409 且先前首收不变；同原号异交件仍按 `delivery_conflict` 处理。
- 签件在原有字段外恒带 `joint_steps`（无需合笔时为 `[]`）；合笔签发时每项为 `{"joint": ..., "members": [{"identity": ..., "receipt_id": ...}, ...]}`，成员按左右台序，`receipt_id` 与本库实收首执一致。覆盖扩张同时认显式 `reference` 与合笔绑定：任一半被直接选中、被台内前缀覆盖或被引用链纳入时，另一半实收及其台内前缀齐备才签发，否则仍返回原 200 `pending`。
- 错误状态沿用总约定：字段/载体不合法 400 `invalid_request`；未知课 404 `lesson_not_found`、未知合笔号或查无正式原号 404（`joint_not_found`/`mark_not_found`）；登记异参、同课重复组、认可异参、占号冲突、串组与失格均 409。查询不写状态；认可原执与已签件均可在失答或重开后按原参复领。
