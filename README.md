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
