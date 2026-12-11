# ReelJoin 双机位档案剪辑台

项目使用 Python 3.11 标准库。以下命令在项目目录执行。

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src pytest -q
export PYTHONPATH=src
python3 -m reeljoin --db /tmp/reel-demo.sqlite3 demo '{"frames":12}'
python3 -m reeljoin bench '{"frames":120,"runs":10}'
python3 -m reeljoin fuzz '{"frames":24,"runs":10,"seed":175}'
```

`pytest` 可用于已安装这个测试运行器的环境。剪辑台接收同一卷档案的 A、B 两路损伤评分。剪辑列表约束相邻镜头，读取会话从选定版本按实际顺序领用素材标识并保存凭证。最终 `finish` 产出真领取记录组成的切单，`export` 导出 JSON，`verify` 可离线核验。

```bash
export PYTHONPATH=src
python3 -m reeljoin --db /tmp/matinee.sqlite3 publish @examples/original.json
python3 -m reeljoin --db /tmp/matinee.sqlite3 begin '{"clip":"concert","revision":"original","reader":"booth"}'
python3 -m reeljoin --db /tmp/matinee.sqlite3 deliver '{"reader":"booth","token":"take-1"}'
python3 -m reeljoin --db /tmp/matinee.sqlite3 download '{"reader":"booth","token":"take-1"}'
python3 -m reeljoin --db /tmp/matinee.sqlite3 status '{"reader":"booth"}'
```

素材下载返回交给剪辑器的素材定位数据、实际领用凭证和定位数据校验值。库中保存索引而非大型视频文件。参见 [操作规范](docs/SPEC.md) 及 [数据设计](docs/DESIGN.md)。

## 分片一致与在读接力（examples 实测）

评分分片只是传输封装：`seams.json`（分片 `[帧1] | [帧2-3]`）与同素材整包的 `preview` 都得到首帧 `B`、整条 `BBB`、总代价 `2`；`fuzz` 的分片对照不再产生任何机位或代价差异。

```bash
export PYTHONPATH=src
python3 -m reeljoin --db /tmp/matinee.sqlite3 publish @examples/original.json
python3 -m reeljoin --db /tmp/matinee.sqlite3 begin '{"clip":"concert","revision":"original","reader":"booth"}'
for t in take-1 take-2 take-3; do
  python3 -m reeljoin --db /tmp/matinee.sqlite3 deliver "{\"reader\":\"booth\",\"token\":\"$t\"}"
done
python3 -m reeljoin --db /tmp/matinee.sqlite3 publish @examples/rescored.json
python3 -m reeljoin --db /tmp/matinee.sqlite3 adopt '{"reader":"booth","revision":"rescored"}'
```

`original.json` 前三帧实领 `A,A,B`（接点 `B` 仅连续 1 帧）。`rescored.json` 从该接点的安全最优续段是 `B,A,A`（新版代价 8、1 次切镜），而原余段 `B,B,B` 按新版评分计为 21、0 次切镜：更便宜但增加切镜，保守策略返回 `adopted=false / rejected-extra-cuts` 并保留原会话；继续 `take-4..6` 后 `finish`+`export` 得到全 `original` 来源的 `AABBBB`，损伤 0、切镜 1、总价 1。成功令牌在新进程重试仍返回同一凭证，游标不推进。

`examples/original-late-cut.json` 把原计划做成 `AABBBA`：同样发前三帧后采纳 `rescored`，原余段 `B,B,A` 按新版计 15（1 切），安全新续段 `B,A,A` 计 8（1 切，切镜不增加），`adopt` 生效。实际导出剪辑为混合来源 `AABBAA`：前三帧 `original-A-1/original-A-2/original-B-3`，续段 `rescored-B-4`（损伤 7）、`rescored-A-5`、`rescored-A-6`；实测损伤 7、切镜 2（帧 3、帧 5）、总价 9。`examples/camera-gap.json` 在独立台账中复扫（帧 4 的 `B` 为 `null`）时，从 `AAB` 前缀找不到合规续段，`adopt` 明确拒绝且旧会话可继续；新会话直接开始该版本则正常领 `BBBAAA`（帧 4 取可用的 `A`）。

针对性回归在 `tests/test_relay.py`（含跨进程令牌重试与 HTTP 接力），运行：

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## 档案工作站

```bash
PYTHONPATH=src python3 -m reeljoin --db /tmp/matinee.sqlite3 serve
curl -fsS http://127.0.0.1:22860/healthz
curl -fsS http://127.0.0.1:22860/routes
```

`/routes` 发布接口及方法。HTTP 和 CLI 从同一路径打开 SQLite 时共享剪辑进度。

## 可选容器方式

```bash
docker compose up -d --build
docker compose down
```
