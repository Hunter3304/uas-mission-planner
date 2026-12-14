# Iteration 027 — F11 独立实验路网

此实验实现 [Iteration 027 计划](../../plan/iteration-027.md) 的第一版建网与结构验证。它复用冻结审计的 PBF 解码器，重建源节点驱动的有向多重图。它没有接入现有 A1 或 H–D–E–O 运行入口。

## 复现步骤

在仓库根目录执行以下命令。为两个输出参数指定新的文件名。图构建器会拒绝覆盖已有图文件。

```powershell
backend/.venv/Scripts/python.exe -B doc/audits/phase2/osm_ids.py ../../tmp/f11-iteration027-decoded.json
backend/.venv/Scripts/python.exe -B doc/experiments/iteration-027/reconstruct.py --study data/hannover-part1-v4 --decoded ../../tmp/f11-iteration027-decoded.json --output ../../tmp/f11-iteration027-network.json
backend/.venv/Scripts/python.exe -B doc/experiments/iteration-027/validate.py --artifact ../../tmp/f11-iteration027-network.json
```

图构建器对照冻结清单验证 PBF 和 GeoPackage 哈希，并逐条检查历史道路清单、顶点顺序及涉及建图的标签。输出保留原始节点和道路、图状态、有向边、判定记录和输入哈希。验证脚本可独立运行合成案例。传入实验图后，它检查每条边的源引用、审计中的楼梯、步行单向、受限节点和两处同层接头。

## 2026 年 12 月 14 日本地验证

- 重新解码得到 90,842 条原始 way 和 280,388 个原始节点，输出哈希与此前审计中间文件一致。
- 第一版生成 214,091 个图状态和 471,095 条有向边（含桥隧端点转接），有 2,879 个弱连通分量。分别构建两次用时约 24 秒和 22 秒，两个约 132 MB 的输出文件逐字节一致。SHA-256 为 `15a8b1e89d68b89f423a785a0cdc5b6d54d8259446738ce2a4ebb0e934ae243d`。
- 合成案例、历史审计节点检查及全部有向边的来源校验均通过。输出保存在本地临时目录。图统计和结构检查不构成完整验收。

## 第一版政策与仍待核验的范围

- 沿用历史道路类别筛选，并按节点和道路的显式通行标签应用公共步行限制。受限节点在这个实验版本中也不作为端点。普通车辆单向不改变步行方向。
- 同一原始节点保留楼层及有效层级状态。明确的桥隧端点在共享原始节点、楼层相同并接地面道路时可以转接。其余不兼容状态进入复核记录。这条桥隧端点规则仍需抽样审查。
- 原始道路范围沿用冻结 GeoPackage 中已有的道路线要素。当前实现没有增加边界裁剪，也没有从 PBF 引入清单以外的道路。
- 审计解码器面向这份冻结 PBF 的 packed ways 和 dense nodes。关系成员及 turn restrictions、复杂楼层连接、条件通行、传送设备和设施吸附仍待处理。第一版将遇到的相关节点或道路标签记录为待复核项。
- 当前验证覆盖一组结构样例和原始边追溯。完整历史 OD 对照、结构抽样、异常连通分量解释及峰值内存测量仍属后续验收工作。图统计不代表暴露或航线影响。
