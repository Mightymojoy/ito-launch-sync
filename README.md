# ITO 新品上市作战图 · 飞书自动同步

本仓库承载《ITO电商上新规划》飞书多维表格的自动同步数据与定时管线，供线上作战图实时读取。

## 同步链路

```
飞书多维表格（tbljqLJy1V5S4cFP）
   │  tenant_access_token → bitable/v1/.../records
   ▼
GitHub Actions（每 2 小时 + 手动/事件触发）
   │  python sync_feishu.py
   ▼
docs/schedule_data.json（GitHub Pages 公开可跨域读取）
   │  页面加载时 fetch（带本地快照兜底）
   ▼
线上新品上市部门联动作战图
```

## 数据地址

- GitHub Pages：`https://mightymojoy.github.io/ito-launch-sync/schedule_data.json`
- 原始文件：`https://raw.githubusercontent.com/Mightymojoy/ito-launch-sync/main/docs/schedule_data.json`

## 触发方式

1. **定时**：UTC `0 */2 * * *`（北京时间偶点整，每 2 小时）。
2. **手动**：Actions 页面 → `Sync Feishu Launch Plan` → `Run workflow`。
3. **飞书变更即触发**：在飞书多维表格的自动化中配置「发送 HTTP 请求」：
   - URL：`https://api.github.com/repos/Mightymojoy/ito-launch-sync/dispatches`
   - Method：`POST`
   - Headers：`Accept: application/vnd.github+json`、`Authorization: Bearer <PAT>`（需 `repo` 权限）、`Content-Type: application/json`
   - Body：`{"event_type":"feishu-change"}`

## 凭证

以下 4 项以 GitHub Actions Secrets 保存，不进入仓库代码：

- `FEISHU_APP_ID`
- `FEISHU_APP_SECRET`
- `FEISHU_APP_TOKEN`
- `FEISHU_TABLE_ID`

## 本地复现

```bash
export FEISHU_APP_ID=... FEISHU_APP_SECRET=... FEISHU_APP_TOKEN=... FEISHU_TABLE_ID=...
python sync_feishu.py
```
