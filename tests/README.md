# 回归套件说明（tests/ 随仓库提供；发布包不含）

`tests/` 随仓库提供：本地回归与 CI 行为回归都跑它。发布包（Release 资产 / `install.sh`
部署内容）由 `.gitattributes` 的 `tests/ export-ignore` 强制排除，不随成品分发。

## 运行

```bash
bash tests/run_checks.sh          # 快速静态+行为门禁（无需 root / Docker / 网络；CI 也跑这一份）
bash tests/comprehensive_test.sh  # 完整套件（部分用例需要 Docker）
```

## CI 跑哪一份

- GitHub `syntax` job 与 CNB `main.push` / `pull_request` 的 `syntax` stage：静态门禁之后执行
  `bash tests/run_checks.sh`（非 root / 无 Docker / 无网络，确定性重复）。
- `tests/comprehensive_test.sh` 与 `tests/acceptance/` 需要 Docker / root / 网络，不进 CI；
  在本地与验证服务器执行（计数见 README「真机验证」表）。
- 新增测试必须登记到 `comprehensive_test.sh` 的 `BASH_TESTS` / `PY_TESTS`；未登记的文件会让
  套件直接失败。

## 权威口径

**只有 Linux 上能全绿**：Python 侧依赖 `fcntl` 等 Unix 专属模块（`cluster_nodes.py`
→ `archive_transfer.py` → `docker_migration_remote.py` 导入链）。计数以实际运行为准
（当前：`run_checks.sh` 221 项；`comprehensive_test.sh` bash 3 个 + python 38 个模块）。

## Windows（Git Bash）预期假红

1. `python3` 常解析到 WindowsApps 占位 stub（`/c/Users/motao/AppData/.../WindowsApps/python3`），
   会让所有 python3 检查静默失败。解决：
   ```bash
   mkdir -p .scratch/bin && ln -sf /c/Python313/python.exe .scratch/bin/python3
   PATH="$PWD/.scratch/bin:$PATH" bash tests/run_checks.sh
   ```
2. 管道输出默认 cp936 编码，中文断言会误判。套件在检测到 Windows 时已自动
   `PYTHONUTF8=1`；手动调用其他脚本时也建议带上。
3. `fcntl` 导入链相关检查项必然失败（当前为「编排常量」等少数项），属平台限制不是回归。
