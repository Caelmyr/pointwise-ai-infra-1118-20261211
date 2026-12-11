# 档案评分、领用与验单

`publish` 接收 `clip`、`revision`、`dwell`、`fee` 和 `shards`。每个分片覆盖若干相邻物理帧，可以乱序交付，整组最终覆盖从 1 起的无洞帧轴。每个帧记录含 `frame`、`scores` 和 `assets`，后两项的键是 A、B。分值是非负整数，`null` 表示该机位不可用。可用帧的素材引用必须存在。整卷的版本不可改写。复扫评分可以形成同一卷的新版本，帧轴和剪接规则保持一致。

镜头连续长度由已有发放决定。相同机位可一直走；满足 `dwell` 前不能换机位。每次真正切换摄像机都会产生 `fee`。首个镜头无需付切换费，尾段可以结束于尚未满长的新镜头。当前剪辑台可用 `preview` 看剪辑方案、切片交界与实算代价。

| 动作 | 数据 | 结果 |
|---|---|---|
| `publish` / `plan` | 评分记录，查询给 `clip` 和 `revision` | 保存或取出切单 |
| `begin` | `clip`, `revision`, `reader` | 建立一次在读会话 |
| `deliver` / `receipt` / `download` | `reader`, `token` | 推进或回读同一发放，下载原素材定位数据 |
| `adopt` | `reader`, `revision` | 选择同卷新版 |
| `status` / `next-frame` | `reader`，后者可选 `revision` | 实际进度或指定版本的下一帧 |
| `finish` / `manifest` | `reader` | 完成剪辑及按来源整理素材区段 |
| `artifact` / `export` | `reader`，导出另给 `file` | 获取或写出已领取素材组成的产物 |
| `verify` | `file` | 在独立进程复核已导出的剪辑 |

已成功的领用令牌再次提交会读出原记录。旧记录始终保留自身素材和评分版本。`history` 可按位置分页，`ledger` 读取实际事务，`cut-review` 用新版分数检查已交付的剪辑，并保留来源。
