#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""云端同步：从飞书多维表格 API 拉取最新记录，写入 docs/schedule_data.json。

凭证全部来自环境变量（GitHub Actions Secrets），不入库。
输出结构与本地 _extract_data.py 完全一致，供作战图页面直接读取。
"""
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone, timedelta

CST = timezone(timedelta(hours=8))
EXCLUDE_FIELDS = {"父记录"}
FEISHU_TYPE_DATE = 5
FEISHU_TYPE_FORMULA = 1001
FEISHU_TYPE_CREATETIME = 1002
OUT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs", "schedule_data.json")


def post(url, data, token=None):
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, data=json.dumps(data, ensure_ascii=False).encode("utf-8"),
                                 headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def get(url, token):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def get_token(cfg):
    r = post("https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
             {"app_id": cfg["app_id"], "app_secret": cfg["app_secret"]})
    if r.get("code") != 0 or not r.get("tenant_access_token"):
        raise RuntimeError("获取 token 失败: %s" % r)
    return r["tenant_access_token"]


def fetch_all_records(token, app_token, table_id):
    all_items = []
    page_token = ""
    while True:
        params = "page_size=100"
        if page_token:
            params += "&page_token=" + page_token
        url = f"https://open.feishu.cn/open-apis/bitable/v1/apps/{app_token}/tables/{table_id}/records?{params}"
        r = get(url, token)
        if r.get("code") != 0:
            raise RuntimeError("读表失败: code=%s msg=%s" % (r.get("code"), r.get("msg")))
        data = r.get("data") or {}
        all_items.extend(data.get("items", []))
        if not data.get("has_more") or not data.get("page_token"):
            break
        page_token = data["page_token"]
    return all_items


def fetch_table_fields(token, app_token, table_id):
    url = f"https://open.feishu.cn/open-apis/bitable/v1/apps/{app_token}/tables/{table_id}/fields"
    r = get(url, token)
    if r.get("code") != 0:
        raise RuntimeError("获取字段列表失败: code=%s msg=%s" % (r.get("code"), r.get("msg")))
    ordered, date_set, formula_set, modifier_fields, modtime_fields = [], set(), set(), [], []
    for f in (r.get("data") or {}).get("items", []):
        name = f["field_name"]
        if name in EXCLUDE_FIELDS:
            continue
        ordered.append(name)
        ftype = f.get("type")
        if ftype == FEISHU_TYPE_DATE:
            date_set.add(name)
        elif ftype in (FEISHU_TYPE_FORMULA, FEISHU_TYPE_CREATETIME):
            formula_set.add(name)
        if any(p in name for p in ("修改人", "最后修改人", "修改者", "操作人")):
            modifier_fields.append(name)
        elif any(p in name for p in ("修改时间", "最后修改时间", "更新时间")):
            modtime_fields.append(name)
    return ordered, date_set, formula_set, modifier_fields, modtime_fields


def extract_person(value):
    if value is None:
        return ""
    if isinstance(value, list):
        return ", ".join((u.get("name") or u.get("id") or str(u)) if isinstance(u, dict) else str(u) for u in value)
    if isinstance(value, dict):
        return value.get("name") or value.get("id") or str(value)
    return str(value)


def convert_datetime(value):
    if value is None:
        return ""
    if isinstance(value, (int, float)):
        ts = value / 1000.0 if value > 1e12 else float(value) if value > 1e9 else None
        if ts is None:
            return str(value)
        try:
            return datetime.fromtimestamp(ts, tz=CST).strftime("%Y-%m-%d %H:%M")
        except (OSError, OverflowError, ValueError):
            return str(value)
    s = str(value).strip()
    return s[:16] if len(s) >= 16 else s


def convert_date(value):
    if value is None:
        return ""
    if isinstance(value, (int, float)):
        ts = value / 1000.0 if value > 1e12 else float(value) if value > 1e9 else None
        if ts is None:
            return str(int(value)) if value == int(value) else str(value)
        try:
            return datetime.fromtimestamp(ts, tz=CST).strftime("%Y-%m-%d")
        except (OSError, OverflowError, ValueError):
            return str(value)
    s = str(value).strip()
    return s if (len(s) == 10 and s[4] == "-" and s[7] == "-") else s


def main():
    cfg = {
        "app_id": os.environ.get("FEISHU_APP_ID", ""),
        "app_secret": os.environ.get("FEISHU_APP_SECRET", ""),
        "app_token": os.environ.get("FEISHU_APP_TOKEN", ""),
        "table_id": os.environ.get("FEISHU_TABLE_ID", ""),
    }
    missing = [k for k, v in cfg.items() if not v]
    if missing:
        raise RuntimeError("缺少环境变量: %s" % ", ".join(missing))

    token = get_token(cfg)
    records_raw = fetch_all_records(token, cfg["app_token"], cfg["table_id"])
    ordered_fields, date_fields, formula_fields, modifier_fields, modtime_fields = \
        fetch_table_fields(token, cfg["app_token"], cfg["table_id"])

    now = datetime.now(CST)
    modifier_set, modtime_set = set(modifier_fields), set(modtime_fields)
    output_records = []
    for raw in records_raw:
        fields = raw.get("fields") or {}
        row = {}
        for f in ordered_fields:
            if f in formula_fields:
                row[f] = ""
                continue
            val = fields.get(f)
            if f in modtime_set:
                row[f] = convert_datetime(val)
            elif f in modifier_set:
                row[f] = extract_person(val)
            elif f in date_fields:
                row[f] = convert_date(val)
            elif isinstance(val, list):
                row[f] = ", ".join(str(v) for v in val)
            else:
                row[f] = "" if val is None else str(val)
        output_records.append(row)

    result = {
        "meta": {
            "source": "飞书多维表格（API 直连）",
            "tableId": cfg["table_id"],
            "today": now.strftime("%Y-%m-%d"),
            "fetchedAt": now.strftime("%Y-%m-%d %H:%M:%S"),
            "dateFields": sorted(date_fields),
            "auditFields": modifier_fields + modtime_fields,
        },
        "fields": ordered_fields,
        "records": output_records,
    }
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print("fetched %d records / %d fields -> %s" % (len(output_records), len(ordered_fields), OUT_PATH))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("sync failed:", e, file=sys.stderr)
        sys.exit(1)
