"""Isolated PostgreSQL schema. No mutations to the running workspace."""

import uuid, os, io, base64
from concurrent.futures import ThreadPoolExecutor
import pytest, psycopg
from fastapi.testclient import TestClient
from openpyxl import load_workbook, Workbook
os.environ["ASTRAEA_TEST"] = "1"
from server import app
from engine import db, ROOT, create_book, log, verify, cutoff
from excel import template

P = "2097-01"


@pytest.fixture(scope="module", autouse=True)
def sandbox():
    name = "qa_" + uuid.uuid4().hex
    with db() as c:
        c.execute("create schema " + name)
    os.environ["PGOPTIONS"] = "-c search_path=" + name
    try:
        with db() as c:
            c.execute((ROOT / "schema.sql").read_text())
            create_book(c, "QA")
            create_book(c, "OTHER")
            for l in [1, 2]:
                c.execute("insert into period(l,p) values(%s,%s)", (l, P))
                c.execute(
                    "insert into store values(%s,'MF001','测试门店','第一组','2020-03-01')",
                    (l,),
                )
            c.execute("insert into period(l,p) values(2,'2001-01')")
            log(c, 1, "系统", "初始化")
        yield
    finally:
        os.environ.pop("PGOPTIONS")
        with db() as c:
            c.execute("drop schema " + name + " cascade")


def client(role):
    a = TestClient(app, headers={"x-astraea": "1"})
    assert a.post("/api/login", json={"role": role}).status_code == 200
    return a


def api(a, op, status=200, **b):
    r = a.post("/api/" + op, json={"l": 1, "p": P, **b})
    assert r.status_code == status, (op, r.status_code, r.text[:200])
    return r.json() if "json" in r.headers.get("content-type", "") else r.content


def data(**kw):
    return dict(
        dict(
            s="MF001",
            dt=P + "-02",
            memo="测试",
            key=uuid.uuid4().hex,
            lines=[dict(code="1002", amt="100.05"), dict(code="6001", amt="-100.05")],
        ),
        **kw,
    )


def test_validation():
    a = client("制单")
    api(a, "write", 422, **data(source="审批"))
    api(a, "write", 422, **data(memo="#approval 测试"))
    api(a, "write", 422, **data(l=2, p="2001-01", dt="2001-01-01"))
    api(a, "write", 422, **data(s="MF666"))
    api(a, "write", 422, **data(dt="2004-01-01"))
    api(
        a,
        "write",
        422,
        **data(lines=[dict(code="1002", amt=1), dict(code="6001", amt=-2)]),
    )
    api(
        a,
        "write",
        422,
        **data(lines=[dict(code="1002", amt="0.001"), dict(code="6001", amt="-0.001")]),
    )
    assert str(cutoff("2026-12")) == "2027-01-07"
    assert api(a, "state")["vouchers"] == []


def test_access():
    a = client("管理层")
    assert api(a, "state")["stores"] == []
    for op in ["write", "audit", "detail", "export", "next", "download"]:
        api(a, op, 403)
    api(client("审计"), "write", 403, **data())
    api(TestClient(app, headers={"x-astraea": "1"}), "state", 401)
    assert TestClient(app).post("/api/login", json={}).status_code == 403


def test_concurrent_numbering():
    def one(_):
        return api(client("制单"), "write", **data(l=2))["n"]

    with ThreadPoolExecutor(6) as pool:
        ids = list(pool.map(one, range(16)))
    assert sorted(ids) == list(range(1, 17))
    assert len(api(client("审核"), "state", l=2)["vouchers"]) == 16


def test_post_reverse_and_lock():
    a, b, c = map(client, ["制单", "审核", "过账"])
    api(
        b,
        "contract",
        s="MF001",
        partner="股东",
        rate=30,
        threshold=80,
        extra=10,
        floor_amt=20,
    )
    raw = data(
        draft=True,
        source="审批",
        approval="T-001",
        file=base64.b64encode(b"%PDF-1.7\nQA").decode(),
    )
    v = api(a, "write", **raw)["id"]
    api(a, "write", 422, **raw)
    api(a, "detail", 422, l=2, id=v)
    assert api(a, "download", id=v).startswith(b"%PDF")
    api(a, "提交", id=v)
    api(a, "审核", 403, id=v)
    api(c, "过账", 422, id=v)
    api(b, "审核", id=v)
    assert float(api(b, "state")["summary"]["income"]) == 0
    api(c, "过账", id=v)
    doc = api(b, "state")
    assert float(doc["shares"][0]["due"]) == 32.02
    assert float(doc["summary"]["cash"]) == 100.05
    with pytest.raises(psycopg.errors.RaiseException):
        with db() as conn:
            conn.execute("update voucher set memo='X' where id=%s", (v,))
    with pytest.raises(psycopg.errors.RaiseException):
        with db() as conn:
            conn.execute("delete from entry where v=%s", (v,))
    with pytest.raises(psycopg.errors.RaiseException):
        with db() as conn:
            conn.execute("update audit set detail='X'")
    rv = api(a, "红冲", id=v, dt=P + "-03")["id"]
    api(a, "红冲", 409, id=v, dt=P + "-03")
    api(b, "审核", id=rv)
    api(c, "过账", id=rv)
    assert float(api(a, "state")["summary"]["profit"]) == 0
    wb = Workbook()
    ws = wb.active
    ws.append(template)
    ws.append(["external", P + "-04", "MF001", "测试", "1002", "6001", 100.05, ""])
    out = io.BytesIO()
    wb.save(out)
    raw = base64.b64encode(out.getvalue()).decode()
    assert api(a, "preview", file=raw)["errors"] == []
    api(a, "import", file=raw)
    api(a, "import", 422, file=raw)
    vi = api(a, "state")["vouchers"][0]["id"]
    for i in range(4):
        api(b, "next", step=i, evidence="测试节点证据")
    api(b, "next", 422, step=4)
    api(b, "审核", id=vi)
    api(c, "过账", id=vi)
    api(b, "next", step=4, evidence="测试节点证据")
    api(b, "next", step=5, evidence="测试节点证据", store_sign_name="门店甲", supervisor_sign_name="督导乙")
    api(a, "write", 422, **data())
    api(b, "generate", step=6, evidence="测试四表批次证据")
    wb = load_workbook(io.BytesIO(api(b, "four")))
    assert len(wb.sheetnames) == 4 and wb.worksheets[3]["H3"].value == 32.02
    api(b, "next", 422, step=10)
    api(c, "receipt", s="MF001", partner="股东", paid=22, note="不符")
    api(b, "next", step=10, evidence="测试节点证据")
    api(b, "next", 422, step=11)
    api(c, "receipt", s="MF001", partner="股东", paid=32.02, note="复核")
    for i in range(11, 15):
        api(b, "next", step=i, evidence="测试节点证据")
    api(c, "close", step=15, evidence="测试关账证据")
    api(b, "reopen")
    api(b, "reopen", 403)
    api(c, "reopen")
    api(a, "write", 422, **data())
    assert api(a, "audit")["head"]


def test_budget_race():
    b = client("审核")
    api(b, "budget", l=2, amt=100)

    def hold(i):
        a = client("制单")
        return a.post(
            "/api/item",
            json=dict(
                l=2,
                p=P,
                s="MF001",
                category="审批",
                num=f"CP-{i}",
                title="报销",
                amt="60",
                deduction="0",
            ),
        ).status_code

    with ThreadPoolExecutor(2) as pool:
        res = list(pool.map(hold, range(2)))
    assert sorted(res) == [200, 422]
    assert float(api(b, "state", l=2)["reserved"]) == 60


def test_comparison():
    a = client("审核")
    raw = api(a, "export", l=2)
    assert api(a, "compare", l=2, file=base64.b64encode(raw).decode())["diff"] == 0
    wb = load_workbook(io.BytesIO(raw))
    wb.worksheets[0]["D3"] = 123.01
    buf = io.BytesIO()
    wb.save(buf)
    result = api(a, "compare", l=2, file=base64.b64encode(buf.getvalue()).decode())
    assert result["diff"] == 1 and result["errors"][0][2] == "收入"


def test_special_modules():
    """Invoice pool, fixed-asset depreciation and payroll cumulative withholding."""
    a, b, c = client("制单"), client("审核"), client("过账")
    l = api(b, "book", title="专项模块")["l"]
    api(b, "period", l=l, p="2097-02")
    api(b, "store", l=l, p="2097-02", s="MF001", title="专项门店", area="第一组", opened="2020-01-01")

    # invoice pool + VAT trial
    api(a, "invoice_add", l=l, p="2097-02", direction="销项", num="INV001", code="C1",
        dt="2097-02-10", partner="客户甲", amount="1000", tax_rate="13", memo="销项")
    api(a, "invoice_add", l=l, p="2097-02", direction="进项", num="INV002", code="C2",
        dt="2097-02-10", partner="供应商乙", amount="500", tax_rate="13", memo="进项")
    s = api(a, "state", l=l, p="2097-02")["invoice_summary"]
    assert float(s["output_tax"]) == 130 and float(s["input_tax"]) == 65 and float(s["payable"]) == 65
    inv = [x for x in api(a, "state", l=l, p="2097-02")["invoices"] if x["direction"] == "销项"][0]
    api(a, "invoice_void", l=l, p="2097-02", id=inv["id"])
    s = api(a, "state", l=l, p="2097-02")["invoice_summary"]
    assert float(s["output_tax"]) == 0 and float(s["payable"]) == -65

    # fixed asset: monthly depreciation 190, voucher posted
    api(b, "asset_add", l=l, p="2097-02", code="FA001", title="设备", category="设备",
        s="MF001", acquired="2097-01-10", original="12000", salvage_rate="5", life_months=60)
    assert api(b, "asset_depreciate", l=l, p="2097-02")["count"] == 1
    st = api(b, "state", l=l, p="2097-02")
    assert float(st["assets"][0]["monthly"]) == 190 and float(st["assets"][0]["accum"]) == 190
    v = [x for x in st["vouchers"] if x["source"] == "折旧"][0]
    api(b, "审核", l=l, p="2097-02", id=v["id"])
    api(c, "过账", l=l, p="2097-02", id=v["id"])
    assert api(b, "asset_depreciate", l=l, p="2097-02")["count"] == 0

    # payroll: 12000 gross, 800 social, 1000 special -> tax 156
    api(a, "payroll_add", l=l, p="2097-02", s="MF001", employee="张三",
        gross="12000", social="800", special="1000")
    row = api(a, "state", l=l, p="2097-02")["payroll"][0]
    assert float(row["tax"]) == 156 and float(row["net"]) == 11044
    assert api(a, "payroll_voucher", l=l, p="2097-02")["count"] == 1
    st = api(a, "state", l=l, p="2097-02")
    pv = [x for x in st["vouchers"] if x["source"] == "工资"][0]
    api(b, "审核", l=l, p="2097-02", id=pv["id"])
    api(c, "过账", l=l, p="2097-02", id=pv["id"])
    assert float(api(c, "state", l=l, p="2097-02")["summary"]["cost"]) == 12190

    # next month cumulative bracket: cumulative taxable 48,700 -> cum tax 2,350, less prior 156 = 2,194
    api(b, "period", l=l, p="2097-03")
    api(a, "payroll_add", l=l, p="2097-03", s="MF001", employee="张三",
        gross="50000", social="500", special="1000")
    row = api(a, "state", l=l, p="2097-03")["payroll"][0]
    assert float(row["tax"]) == 2194


def test_v2_governance():
    """V2.0 四方整改：节点证据、双签、勾稽、复算、工单、会员、导入、发票结转、工资锁与质控包。"""
    a, b, c, d = client("制单"), client("审核"), client("过账"), client("审计")
    l = api(b, "book", title="V2治理账套")["l"]
    api(b, "period", l=l, p=P)
    api(b, "store", l=l, p=P, s="MF001", title="治理门店", area="第一组", opened="2020-01-01")
    v0 = api(a, "write", **data(l=l, p=P))["id"]
    api(b, "审核", l=l, p=P, id=v0)
    api(c, "过账", l=l, p=P, id=v0)
    # 发票税结转：开票→结转→凭证过账；二次结转禁止
    api(a, "invoice_add", l=l, p=P, direction="销项", num="V2-INV1", code="C1",
        dt=P + "-10", partner="客户甲", amount="1000", tax_rate="13", memo="销项")
    api(a, "invoice_carry", l=l, p=P)
    api(a, "invoice_carry", 422, l=l, p=P)
    iv = [x for x in api(b, "state", l=l, p=P)["vouchers"] if x["source"] == "发票"][0]
    api(b, "审核", l=l, p=P, id=iv["id"])
    api(c, "过账", l=l, p=P, id=iv["id"])
    assert api(b, "state", l=l, p=P)["invoice_recon"]["status"] == "已结转"
    # 员工主档 + 职级工时工资 + 锁表（生成四表前完成）
    api(b, "employee_add", l=l, p=P, code="E001", name="测试员工", s="MF001", grade=1, hired="2024-01-01")
    emp = api(b, "state", l=l, p=P)["employees"][0]
    api(a, "payroll_add", l=l, p=P, employee_id=emp["id"], gross="12000", social="800", special="1000", hours=176)
    assert float(api(a, "state", l=l, p=P)["payroll"][0]["tax"]) == 156
    api(b, "payroll_lock", l=l, p=P)
    api(a, "payroll_add", 422, l=l, p=P, employee_id=emp["id"], gross="12000", social="800", special="1000", hours=176)

    # node evidence required; 6号双签
    api(b, "next", 422, l=l, p=P, step=0)
    api(b, "next", l=l, p=P, step=0, evidence="上游表已到")
    api(b, "next", l=l, p=P, step=1, evidence="图书文创已到")
    api(b, "next", l=l, p=P, step=2, evidence="门店填报已到")
    api(b, "next", l=l, p=P, step=3, evidence="督导审核完成")
    api(b, "next", l=l, p=P, step=4, evidence="财务审核完成")
    api(b, "diff_add", l=l, p=P, s="MF001", cell="D2", ours="100", theirs="90", delta="10", basis_voucher="记-1")
    api(b, "next", 422, l=l, p=P, step=5, evidence="定稿尝试", store_sign_name="店长甲", supervisor_sign_name="督导乙")
    tid = api(b, "state", l=l, p=P)["diff_tickets"][0]["id"]
    api(b, "diff_sign", l=l, p=P, id=tid, signer_role="门店", signer_name="店长甲")
    api(b, "diff_sign", l=l, p=P, id=tid, signer_role="督导", signer_name="督导乙")
    api(b, "next", l=l, p=P, step=5, evidence="定稿双签", store_sign_name="店长甲", supervisor_sign_name="督导乙")

    # 勾稽 + 生成四表
    r = api(b, "recon_run", l=l, p=P)
    assert r["diff"] == 0
    api(b, "generate", l=l, p=P, step=6, evidence="四表批次")

    # 独立复算（审计岗用四表回传）+ 质控包导出
    raw = api(b, "four", l=l, p=P)
    rr = api(d, "recalc_submit", l=l, p=P, file=base64.b64encode(raw).decode())
    assert rr["diff"] == 0
    wb = load_workbook(io.BytesIO(api(b, "quality_export", l=l, p=P)))
    assert "勾稽校验表" in wb.sheetnames and "独立复算回执" in wb.sheetnames

    # 导入批次登记：A/B 合计校验
    imp = api(a, "import_register", l=l, p=P, kind="月报", file_name="月报.xlsx",
              file=base64.b64encode(b"demo").decode(), total_a="100", total_b="100", rows=10)
    assert imp["status"] == "已校验"

    # 会员卡：消费五项、先本金后赠送、退卡只退本金
    api(a, "member_card_add", l=l, p=P, s="MF001", card_no="MC-T1", principal="1000", gift="200", deposit="200", joined_at=P + "-01")
    card = api(a, "state", l=l, p=P)["members"][0]
    api(a, "member_tx_add", l=l, p=P, card=card["id"], dt=P + "-02", kind="消费",
        list_price="500", paid="300", discount="200", principal_used="300", gift_used="0", note="测试消费")
    api(a, "member_tx_add", l=l, p=P, card=card["id"], dt=P + "-03", kind="充值",
        recharge="1000", principal_add="1000", gift_add="0", effective=True, note="因余额不足当次消费而充值")
    api(a, "member_tx_add", l=l, p=P, card=card["id"], dt=P + "-04", kind="消费",
        list_price="300", paid="200", discount="100", principal_used="200", gift_used="0", note="充值后消费")
    info = api(a, "member_refund", l=l, p=P, card=card["id"], note="人工确认最后一次有效充值后优惠100")
    assert float(info["principal"]) == 1500 and float(info["refundable"]) == 1400
    assert api(a, "state", l=l, p=P)["members"][0]["status"] == "已退卡"

    # R6 反例：同店同已确认合同再加一条未确认合同（合伙人粒度），必须被勾稽抓出
    with db() as c:
        c.execute(
            "insert into contract(l,p,s,partner,rate,floor_amt,threshold,extra,confirmed,contract_no,min_return,tail_owner,carry_months) "
            "values(%s,%s,'MF001','已确认甲',50,0,0,0,true,'R6-TEST-A',0,'门店',0)",
            (l, P),
        )
        c.execute(
            "insert into contract(l,p,s,partner,rate,floor_amt,threshold,extra,confirmed,contract_no,min_return,tail_owner,carry_months) "
            "values(%s,%s,'MF001','未确认乙',50,0,0,0,false,'R6-TEST-B',0,'门店',0)",
            (l, P),
        )
    r6 = api(b, "recon_run", l=l, p=P)
    assert r6["diff"] == 1 and any(x["code"] == "R6" and not x["ok"] for x in r6["rules"])
    api(b, "quality_export", 422, l=l, p=P)
    api(b, "export", 422, l=l, p=P)

    # 员工主档 + 职级工时工资 + 锁表
    # （已在生成四表前完成）


def test_local_password(monkeypatch, tmp_path):
    import server, json
    from argon2 import PasswordHasher

    config = tmp_path / "accounts.json"
    secret = uuid.uuid4().hex
    config.write_text(json.dumps({"审核": PasswordHasher().hash(secret)}))
    monkeypatch.setattr(server, "authfile", config)
    monkeypatch.setattr(server, "protected", True)
    a = TestClient(app, headers={"x-astraea": "1"})
    api(a, "login", 403, role="审核", password="wrong")
    api(a, "login", role="审核", password=secret)
    assert api(a, "mode")["role"] == "审核"
    config.unlink()
    api(a, "state", 503)


def test_v23_opening_bank_year():
    a, b, c = map(client, ["制单", "审核", "过账"])
    LP = "2097-01"
    with db() as conn:
        conn.execute("insert into period(l,p) values(2,%s) on conflict do nothing", (LP,))
    api(b, "opening_import", l=2, p=LP, text="1002,100000\n2202,-100000")
    st = api(b, "state", l=2, p=LP)
    cash = next(x for x in st["accounts"] if x["id"] == "1002")
    assert float(cash["opening"]) == 100000
    v = api(a, "write", **data(l=2, p=LP, dt=LP + "-02"))["id"]
    api(b, "审核", l=2, p=LP, id=v)
    api(c, "过账", l=2, p=LP, id=v)
    csv = (
        "日期,摘要,收入,支出,余额,流水号\n"
        + LP + "-02,销售回款,100.05,0,100100.05,B001\n"
        + LP + "-03,银行手续费,0,50,100050.05,B002"
    )
    r = api(a, "bank_import", l=2, p=LP, csv=csv)
    assert (r["inserted"], r["skipped"]) == (2, 0)
    r = api(a, "bank_import", l=2, p=LP, csv=csv)
    assert (r["inserted"], r["skipped"]) == (0, 2)
    r = api(a, "bank_auto_match", l=2, p=LP)
    assert r["matched"] == 1
    st = api(a, "state", l=2, p=LP)
    assert st["bank"]["matched"] == 1 and st["bank"]["unmatched"] == 1
    assert float(st["bank"]["unmatched_out"]) == 50
    r = api(a, "approval_import", l=2, p=LP,
            text="SP-2097-001,2097-01-05,MF001,水电费,120.00\n")
    assert r["inserted"] == 1
    r = api(a, "approval_import", l=2, p=LP,
            text="SP-2097-001,2097-01-05,MF001,水电费,120.00\n")
    assert r["skipped"] == 1
    r = api(a, "pos_daily_import", l=2, p=LP,
            text="2097-01-06,MF001,500.00,80.00\n")
    assert r["inserted"] == 1
    r = api(a, "pos_daily_import", l=2, p=LP,
            text="2097-01-06,MF001,500.00,80.00\n")
    assert r["skipped"] == 1
    st = api(a, "state", l=2, p=LP)
    assert st["integration"]["approval"] == 1 and st["integration"]["pos"] == 1
    with db() as conn:
        conn.execute("insert into period(l,p) values(2,'2097-12') on conflict do nothing")
    v = api(a, "write", l=2, p="2097-12", **dict(
        s="MF001", dt="2097-12-31", memo="年结测试", key=uuid.uuid4().hex,
        lines=[dict(code="1002", amt="100"), dict(code="4103", amt="-100")],
    ))["id"]
    api(b, "审核", l=2, p="2097-12", id=v)
    api(c, "过账", l=2, p="2097-12", id=v)
    r = api(b, "year_close", l=2, p="2097-12")
    assert r["created"] == 1
    with db() as conn:
        rows_e = conn.execute(
            "select code,amt from entry where v=%s order by seq", (r["ids"][0],)
        ).fetchall()
    amts = {x["code"]: float(x["amt"]) for x in rows_e}
    assert amts["4103"] == 100 and amts["4104"] == -100
    assert sum(amts.values()) == 0


def test_v23_scope_helpers():
    import server
    from server import apply_scope
    orig = server.get_account
    try:
        server.get_account = lambda a: (
            {"data_scope": "all"} if a == "u1" else
            {"data_scope": "custom", "stores": "MF001, MF002"} if a == "u2" else None
        )
        assert server.account_scope(None) is None
        assert server.account_scope("u1") is None
        assert server.account_scope("u2") == {"MF001", "MF002"}
    finally:
        server.get_account = orig
    d = {
        "stores": [
            {"id": "MF001", "income": "100", "cost": "40"},
            {"id": "MF002", "income": "50", "cost": "10"},
        ],
        "vouchers": [{"s": "MF001", "id": 1}, {"s": "MF002", "id": 2}],
        "summary": {"income": "150", "cost": "50", "profit": "100", "scope": "全部"},
    }
    out = apply_scope(d, {"MF001"})
    assert [x["id"] for x in out["stores"]] == ["MF001"]
    assert [x["id"] for x in out["vouchers"]] == [1]
    assert out["summary"]["income"] == 100 and out["summary"]["profit"] == 60
    assert out["scope_mode"] == "custom" and out["scope_stores"] == ["MF001"]
