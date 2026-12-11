# ReelJoin 的数据边界

剪辑台用于从两个严格同步的机位恢复一个完整演出卷。评分允许不同出口分片传送，每卷固定物理帧轴和剪接规则。

| 模块 | 负责 | 操作 |
|---|---|---|
| ingest | 解码、索引、可用区间 | inspect, source-sample |
| editing | 路径候选、费用、镜头过渡 | preview, evaluate |
| editions | 冻结源版本、剪辑清单和复核 | plan, manifest |
| playback | 领用、版本、真实指针 | deliver, receipt, adopt |
| archive | 台账、提交、导出 | ledger, export |
| trials | 压力检查、分片回放、练习 | demo, bench, fuzz |
| terminal | 本地与 HTTP 共用的分派 | serve, routes |

一次发放在 SQLite 写入事务内同时更新读头状态和材料凭证。从数据库中读出旧凭证可以可靠处理回应丢失后的重试。只会对状态实际发生变化的动作写入事件。原始版本保存为不可变记录，便于恢复试听及独立复核文件。

路径状态以当前机位与连续长度为单位，通过整数比较记录帧前沿和回溯信息。现有评分快路将输出分片分别处理，`fuzz` 给出由于分片边界产生的实际切单差异。交付动作独立检查真实镜头连续长度；预览的候选记录和剪辑器实际已取走的资料可以分别读回。
