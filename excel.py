import io, zipfile
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
from engine import D, datetime, TZ, require, rnd
from fastapi import Response
from urllib.parse import quote

template = [
    "外部单号",
    "日期",
    "门店编码",
    "摘要",
    "借方科目",
    "贷方科目",
    "金额",
    "审批号",
]


def read_excel(raw):
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
        require(
            len(z.infolist()) < 100
            and sum(t.file_size for t in z.infolist()) < 15000000,
            "工作簿超限",
        )
        sheet = load_workbook(io.BytesIO(raw), read_only=True, keep_links=False).active
        require(
            sheet.max_row and sheet.max_row <= 1001 and sheet.max_column == 8,
            "限定 8 列、1000 笔以内",
        )
        rows = list(sheet.values)
        require(list(rows[0]) == template, "请使用下载的导入模板")
        return rows[1:]
    except Exception:
        require(False, "请检查 XLSX 文件、列名及行数（最多 1000 笔）")


def sheets(doc):
    a = doc["summary"]
    accounts = doc["accounts"]
    fields = {
        "income": "营业收入",
        "cost": "营业支出",
        "profit": "净利润",
        "due": "应分润",
    }
    lines = [x for x in accounts if x["kind"] in ["收入", "支出"]]
    return {
        "月度报表": [
            ["编码", "门店", "督导", "收入", "支出", "净利润"]
            + [x["title"] for x in lines]
        ]
        + [
            [
                x["id"],
                x["title"],
                x["area"],
                *(D(x[k]) for k in ["income", "cost", "profit"]),
                *[
                    D((x["detail"] or {}).get(t["id"], 0))
                    * (-1 if t["kind"] == "收入" else 1)
                    for t in lines
                ],
            ]
            for x in doc["stores"]
        ],
        "月度汇总表": [["指标", "金额（元）"]]
        + [[v, D(a[k])] for k, v in fields.items()],
        "月类别数据汇总": [["类别", "编码", "科目", "发生净额"]]
        + [
            [
                x["kind"],
                x["id"],
                x["title"],
                (D(x["dr"]) - D(x["cr"])) * (-1 if x["kind"] == "收入" else 1),
            ]
            for x in lines
        ],
        "门店分润转账明细表": [
            [
                "编码",
                "合伙人",
                "净利润",
                "比例 %",
                "保底",
                "阶梯起点",
                "增量 %",
                "应转金额",
            ]
        ]
        + [
            [
                x["s"],
                x["partner"],
                *(
                    D(x[k])
                    for k in [
                        "profit",
                        "rate",
                        "floor_amt",
                        "threshold",
                        "extra",
                        "due",
                    ]
                ),
            ]
            for x in doc["shares"]
        ],
    }


def workbook(tables, p, user, version):
    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in tables.items():
        ws = wb.create_sheet(name)
        if name != "导入模板":
            ws.append(
                [
                    f"【财务部】 {p} · {name}   {version}   {user}  {datetime.now(TZ):%F %T}"
                ]
            )
            ws.merge_cells(
                start_row=1, start_column=1, end_row=1, end_column=max(5, len(rows[0]))
            )
            ws.row_dimensions[1].height = 25
        start = ws.max_row + 1 if name != "导入模板" else 1
        for row in rows:
            ws.append(row)
            for cell in ws[ws.max_row]:
                if isinstance(cell.value, str):
                    cell.data_type = "s"
                if cell.row == start:
                    cell.fill = PatternFill("solid", fgColor="203C71")
                    cell.font = Font(color="FFFFFF", bold=True)
                    cell.alignment = Alignment(horizontal="center")
                elif isinstance(cell.value, D):
                    cell.number_format = "#,##0.00;[Red]-#,##0.00"
        ws.freeze_panes = f"B{start + 1}"
        for j in range(1, len(rows[0]) + 1):
            ws.column_dimensions[get_column_letter(j)].width = 28 if j in [2, 4] else 19
    out = io.BytesIO()
    wb.save(out)
    return Response(
        out.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": "attachment; filename*=UTF-8''"
            + quote(
                p
                + "-"
                + (next(iter(tables)) if len(tables) == 1 else "月结四表")
                + ".xlsx"
            )
        },
    )


def quality_sheets(data):
    recon = data.get("recon_latest") or {}
    tables = {
        "勾稽校验表": [
            ["规则", "校验关系", "左值", "右值", "差", "结论", "批次指纹", "时间"]
        ]
        + [
            [x.get("code"), x.get("rule"), x.get("left"), x.get("right"), x.get("diff"),
             "相符" if x.get("ok") else "差异", recon.get("digest"), recon.get("ts")]
            for x in (recon.get("rules") or [])
        ],
        "独立复算回执": [
            ["时间", "复算岗", "批次指纹", "口径版本", "源文件指纹", "差异", "结论"]
        ]
        + [
            [x.get("ts"), x.get("recacler"), x.get("batch_digest"), x.get("metrics_version"),
             x.get("file_sha"), x.get("diff"), x.get("conclusion")]
            for x in (data.get("recalc") or [])
        ],
        "差异工单": [
            ["工单", "门店", "单元格", "我方值", "对方值", "差额", "依据凭证", "状态", "门店签", "督导签", "说明"]
        ]
        + [
            [x.get("id"), x.get("s"), x.get("cell"), x.get("ours"), x.get("theirs"),
             x.get("delta"), x.get("basis_voucher"), x.get("status"), x.get("store_sign_name"),
             x.get("supervisor_sign_name"), x.get("note")]
            for x in (data.get("diff_tickets") or [])
        ],
        "节点证据": [
            ["节点", "名称", "责任岗", "到期日", "状态", "证据说明", "证据指纹", "确认人"]
        ]
        + [
            [x.get("step"), x.get("name"), x.get("owner"), x.get("due_day"), x.get("status"),
             x.get("evidence"), x.get("evidence_sha"),
             " / ".join(f"{c.get('signer_role')}:{c.get('signer_name')}({c.get('decision')})"
                        for c in (x.get("confirms") or []))]
            for x in (data.get("nodes") or [])
        ],
        "审计物证": [["时间", "类型", "名称", "SHA256", "操作人"]]
        + [[x.get("ts"), x.get("kind"), x.get("name"), x.get("sha256"), x.get("actor")]
           for x in (data.get("artifacts") or [])],
        "导入批次": [
            ["时间", "类型", "文件名", "映射版本", "行数", "A 合计", "B 合计", "差", "来源", "状态", "SHA256"]
        ]
        + [[x.get("ts"), x.get("kind"), x.get("file_name"), x.get("mapping_version"),
            x.get("total_rows"), x.get("total_a"), x.get("total_b"), x.get("diff"),
            x.get("source_type"), x.get("status"), x.get("sha256")]
           for x in (data.get("imports") or [])],
        "口径注册表": [["代码", "口径", "规则", "口径值", "生效", "来源"]]
        + [[x.get("code"), x.get("name"), x.get("rule"), x.get("value"), x.get("effective"), x.get("source")]
           for x in (data.get("metrics") or [])],
        "会员卡": [["卡号", "门店", "本金", "赠送", "押金", "状态", "应退本金"]]
        + [[x.get("card_no"), x.get("s"), x.get("principal"), x.get("gift"), x.get("deposit"),
            x.get("status"), (x.get("refund") or {}).get("refundable")]
           for x in (data.get("members") or [])],
    }
    return {
        name: [[str(c) if hasattr(c, "isoformat") else c for c in row] for row in rows]
        for name, rows in tables.items()
    }


def reconcile(doc, raw):
    """Compare independent workbooks by business keys, ignoring row order and watermark."""
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
        require(
            len(z.infolist()) < 120
            and sum(t.file_size for t in z.infolist()) < 20000000,
            "工作簿超限",
        )
        wb = load_workbook(
            io.BytesIO(raw), read_only=True, data_only=True, keep_links=False
        )
        result = []
        count = 0

        def fmt(x):
            return str(rnd(x or 0)) if isinstance(x, (D, int, float)) else str(x or "")

        for n, (title, table) in enumerate(sheets(doc).items()):
            require(title in wb.sheetnames, "缺少工作表 " + title)
            ws = wb[title]
            header = table[0]
            require(
                ws.max_row
                and 2 <= ws.max_row <= 5000
                and ws.max_column
                and ws.max_column <= 32,
                "工作表行列数异常",
            )
            it = ws.values
            next(it)
            require(list(next(it))[: len(header)] == header, title + " 列名不匹配")
            keys = [[0], [0], [1], [0, 1]][n]

            def index(rows):
                out = {}
                for row in rows:
                    if all(a is None for a in row):
                        continue
                    key = tuple(str(row[k]) for k in keys)
                    require(
                        key not in out, title + " 中存在重复业务键 " + " / ".join(key)
                    )
                    out[key] = row
                return out

            actual = index(it)
            expected = index(table[1:])
            for key in sorted(set(actual) | set(expected)):
                code = " / ".join(key)
                if key not in actual or key not in expected:
                    result.append(
                        [
                            title,
                            code,
                            "整行",
                            "有" if key in expected else "缺失",
                            "有" if key in actual else "缺失",
                        ]
                    )
                    continue
                for j, col in enumerate(header):
                    count += 1
                    a = expected[key][j]
                    b = actual[key][j]
                    if fmt(a) != fmt(b):
                        result.append([title, code, col, fmt(a), fmt(b)])
        return dict(count=count, errors=result[:500], diff=len(result))
    except Exception as e:
        if hasattr(e, "detail"):
            raise
        require(False, "请上传同版式 XLSX 四表，公式先在 Excel 中计算并保存")
