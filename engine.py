import calendar, hashlib, json, os, random, re
from pathlib import Path
from datetime import date, datetime
from zoneinfo import ZoneInfo
from decimal import Decimal as D, ROUND_HALF_UP
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from fastapi import HTTPException

ROOT = Path(__file__).resolve().parent
DATA = Path(os.getenv("ASTRAEA_HOME", ROOT.parents[1] / "work")).resolve()
TZ = ZoneInfo("Asia/Shanghai")
roles = ["制单", "审核", "过账", "审计", "管理层"]
accounts = {
    "资产": "1001库存现金 1002银行存款 1122应收账款 1405库存商品 1601固定资产 1602累计折旧",
    "负债": "2202应付账款 2203预收账款 2211应付职工薪酬 2221应交税费 2241其他应付款 222101应交税费—销项税额 222102应交税费—进项税额 222103应交税费—未交增值税",
    "权益": "4001实收资本 4103本年利润 4104利润分配",
    "收入": "6001餐饮收入 6002图书收入 6003文创收入 6051场地租赁 6052其他收入",
    "支出": "6401原物料 6402人力成本 6403租金水电 6601营销费用 6602其他费用 6603手续费 6604图书管理费 6605折旧费用",
}
NODE_DUE = [1, 1, 1, 2, 5, 6, 7, 7, 8, 8, 9, 10, 11, 12, 14]
NODE_OWNER = ["招商部", "图书部", "门店", "督导", "财务部", "门店+督导", "财务部", "财务部", "财务部", "财务部", "督导", "财务部/人事", "财务部", "财务部", "招商部"]
NODE_NAMES = ["股东占比", "图书文创", "门店填报", "督导审核", "财务审核", "确认定稿", "月度报表", "月度汇总", "类别汇总", "分润明细", "分润回单", "工资提取", "差异核对", "分润汇总", "收益回报"]


def acct_parts(x):
    m = re.match(r"(\d{4,6})(.+)$", x)
    require(m, "科目配置有误")
    return m.group(1), m.group(2)


def db():
    return psycopg.connect(
        host=str(DATA / "db"),
        port=55487,
        user="astraea",
        dbname=os.getenv("ASTRAEA_DB", "postgres"),
        row_factory=dict_row,
    )


def require(ok, msg, status=422):
    if not ok:
        raise HTTPException(status, msg)


def digest(x):
    return hashlib.sha256(
        x
        if isinstance(x, bytes)
        else json.dumps(x, sort_keys=True, ensure_ascii=False, default=str).encode()
    ).hexdigest()


def log(c, l, user, action, detail=""):
    c.execute("select pg_advisory_xact_lock(921,%s)", (l,))
    last = c.execute(
        "select digest from audit where l=%s order by id desc limit 1", (l,)
    ).fetchone()
    record = [
        l,
        user,
        action,
        str(detail),
        datetime.now(TZ).isoformat(),
        last["digest"] if last else "-",
    ]
    c.execute(
        "insert into audit(l,actor,action,detail,ts,prev,digest) values(%s,%s,%s,%s,%s,%s,%s)",
        [*record, digest(record)],
    )


def verify(c, l):
    prev = "-"
    for row in c.execute("select * from audit where l=%s order by id", (l,)):
        require(
            prev == row["prev"]
            and digest(
                [row[k] for k in ("l", "actor", "action", "detail", "ts", "prev")]
            )
            == row["digest"],
            "审计链异常",
        )
        prev = row["digest"]
    return prev


def money(x):
    a = D(str(x))
    require(a.is_finite() and abs(a) < 10**14 and a == rnd(a), "金额须为两位以内小数")
    return rnd(a)


def rnd(a):
    return D(a).quantize(D("0.01"), rounding=ROUND_HALF_UP)


def cutoff(p):
    y, m = map(int, p.split("-"))
    return date(y + m // 12, m % 12 + 1, 7)


def period_bounds(p):
    y, m = map(int, p.split("-"))
    return date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])


def iit(taxable):
    """Annual comprehensive income tax quick-deduction table (monthly cumulative withholding)."""
    t = max(D(0), D(taxable))
    for cap, rate, quick in (
        (D("36000"), D("0.03"), D(0)),
        (D("144000"), D("0.10"), D(2520)),
        (D("300000"), D("0.20"), D(16920)),
        (D("420000"), D("0.25"), D(31920)),
        (D("660000"), D("0.30"), D(52920)),
        (D("960000"), D("0.35"), D(85920)),
    ):
        if t <= cap:
            return rnd(t * rate - quick)
    return rnd(t * D("0.45") - D(181920))


def payroll_tax(c, l, p, employee, gross, social, special):
    """Cumulative withholding: current tax = cumulative tax due - prior months tax."""
    rows = c.execute(
        "select p,gross,social,special,tax from payroll where l=%s and employee=%s and p>=%s and p<=%s order by p",
        (l, employee, p[:4] + "-01", p),
    ).fetchall()
    months = len(rows) + 1
    cg = sum((x["gross"] for x in rows), gross)
    cs = sum((x["social"] for x in rows), social)
    csp = sum((x["special"] for x in rows), special)
    taxable = max(D(0), D(cg) - D(cs) - D(csp) - D(5000) * months)
    prior = sum((x["tax"] for x in rows), D(0))
    return max(D(0), rnd(iit(taxable) - prior))


def frozen(period):
    return period["step"] >= 6 or datetime.now(TZ).date() >= cutoff(period["p"])


def create_book(c, title):
    l = c.execute(
        "insert into ledger(title) values(%s) returning id", (title,)
    ).fetchone()["id"]
    for kind, codes in accounts.items():
        for x in codes.split():
            a, t = acct_parts(x)
            c.execute(
                "insert into account values(%s,%s,%s,%s)", (l, a, t, kind)
            )
    seed_registry(c, l)
    seed_grades(c, l)
    return l


def seed_registry(c, l):
    rows = [
        ("OLD_STORE", "老店口径", "2025-01-01 前开业；剔除 MF001/009/019/020/030/048", "81 家", "2026-12", "财务A·现行月报"),
        ("SAME_STORE", "同店口径", "同店可比门店", "87 家", "2026-12", "财务A·现行月报"),
        ("PROFIT_2025", "2025 净利润", "取各月净利之和（非汇总列）", "各月之和", "2026-12", "财务A·现行月报"),
        ("PROFIT_2026", "2026 净利润", "取 2026 净利列 col126", "col126", "2026-12", "财务A·现行月报"),
        ("MATERIAL_RATIO", "物料占比", "物料占比取 col236/237", "col236/237", "2026-12", "财务A·现行月报"),
        ("MEMBER_RATIO", "会员占比", "会员占比取 col184/185/186", "col184/185/186", "2026-12", "财务A·现行月报"),
        ("DEPOSIT", "押金口径", "判据=商品名∪分类含「押金」；报表实收只剔WC（图书文创含包间房），MF全保留；交叉验差0", "WC只剔，MF全留", "2026-12", "示例数据"),
        ("STORE_MASTER", "门店主数据", "划分表201=有码177(确认171+待确认6)+无码24；主数据201=193在营+8闭店；两套非同源不可混用", "201/201", "2026-12", "示例数据"),
        ("REVENUE", "营收确认", "只认 done 的 paid_total；储值/卡赠/售卡/预收禁入营收", "done paid_total", "2026-12", "财务A第1轮"),
        ("PARTNER", "合伙人分润基数", "119仅为名册，不是分润基数；只限「有合同+已确认」", "有合同+已确认", "2026-12", "财务A/C第2轮"),
    ]
    for code, name, rule, value, effective, source in rows:
        c.execute(
            "insert into metric_registry(l,code,name,rule,value,effective,source) values(%s,%s,%s,%s,%s,%s,%s) on conflict(l,code) do nothing",
            (l, code, name, rule, value, effective, source),
        )


def seed_grades(c, l):
    rows = [
        (1, "门店店长", 15, 25, 0, "MF126（08-31终版）"),
        (2, "储备店长", 13, 23, 0, "MF126"),
        (3, "星级伙伴", 12, 22, 0, "MF126"),
        (4, "技能伙伴", 11, 21, 0, "MF126"),
        (5, "正式伙伴", 10, 20, 0, "MF126"),
        (6, "兼职伙伴", 6, 15, 0, "第6级，不是第8级"),
        (7, "固定时薪", 0, 15, 15, "不参与提成，按保底15×工时；2027-01拟改四档(10/11/13/15)"),
    ]
    for level, name, rate, guaranteed, fixed, note in rows:
        c.execute(
            "insert into payroll_grade(l,level,name,rate,guaranteed_hourly,fixed_hourly,note) values(%s,%s,%s,%s,%s,%s,%s) on conflict(l,level) do nothing",
            (l, level, name, D(rate), D(guaranteed), D(fixed), note),
        )


def seed(c):
    r = random.Random(459)
    l = create_book(c, "示例连锁书店")
    cities = "杭州 上海 成都 武汉 深圳 苏州 南京 宁波 重庆 西安 长沙 合肥 厦门 北京 广州 青岛 福州 郑州".split()
    shops = "万象城 天街 湖滨中心 印象城 大悦城 中央公园 新天地 文创园 星光广场 金融中心 滨江里".split()
    for i in range(193):
        c.execute(
            "insert into store values(%s,%s,%s,%s,%s)",
            (
                l,
                "MF%03d" % (i + 1),
                cities[i % 18] + shops[i // 18] + "店",
                f"督导{i % 10 + 1:02d}组",
                date(2024 if i < 87 else 2025 if i < 181 else 2026, 12, 1),
            ),
        )
    seed_registry(c, l)
    seed_grades(c, l)
    for name, total, coded, confirmed, pending, uncoded, note in [
        ("运营门店划分表v261210", 201, 177, 171, 6, 24, "9组201；有码177=确认171+待确认6；无码24；源编码表261120共199条"),
        ("门店主数据", 201, 201, 193, 8, 0, "193在营+8闭店；与划分表201非同源，不可混用"),
    ]:
        c.execute(
            "insert into store_source(l,name,total,coded,coded_confirmed,coded_pending,uncoded,note,sha256) values(%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (l, name, total, coded, confirmed, pending, uncoded, note, digest(name + note)),
        )
    for code, name, s, grade, hired in [
        ("E001", "张伟", "MF001", 1, "2024-03-01"),
        ("E002", "李娜", "MF001", 5, "2025-01-15"),
        ("E003", "王强", "MF002", 1, "2024-06-01"),
        ("E004", "赵敏", "MF002", 6, "2025-09-01"),
        ("E005", "陈晨", "MF003", 3, "2025-03-01"),
        ("E006", "刘洋", "MF003", 7, "2026-03-01"),
    ]:
        c.execute(
            "insert into employee(l,code,name,s,grade,status,hired) values(%s,%s,%s,%s,%s,'在职',%s)",
            (l, code, name, s, grade, date.fromisoformat(hired)),
        )
    c.execute(
        "insert into store_change(l,s,change_type,old_value,new_value,effective_date,reason,actor) values(%s,'MF203','更名','旧门店名','新门店名','2026-01-01','演示：更名沿码','系统'), (%s,'MF001','换组','督导01组','督导02组','2026-01-01','演示：换组留痕','系统')",
        (l, l),
    )
    vs = []
    es = []
    vid = 0
    for month in range(1, 13):
        p = f"2026-{month:02d}"
        c.execute("insert into period(l,p,budget) values(%s,%s,8500000)", (l, p))
        n = 0

        def add(day, s, memo, lines, status="已过账"):
            nonlocal n, vid
            n += 1
            vid += 1
            vs.append(
                (
                    vid,
                    l,
                    p,
                    n,
                    date(2026, month, day),
                    s,
                    memo,
                    "日结",
                    "样例导入",
                    "审核" if status in ("已过账", "待过账") else None,
                    "过账" if status == "已过账" else None,
                    status,
                )
            )
            es.extend(
                (l, vid, j, code, D(amt) / 100)
                for j, (code, amt) in enumerate(lines)
                if amt
            )

        if month == 1:
            add(1, "MF001", "期初投入", [("1002", 500000000), ("4001", -500000000)])
        days = 25 if month == 12 else calendar.monthrange(2026, month)[1]
        count = 193 if month == 12 else 181
        for j in range(119):
            s = "MF%03d" % (j + 1)
            c.execute(
                "insert into partner_roster(l,name,s,contract_status,confirm_status,dispute_note) values(%s,%s,%s,%s,%s,%s) on conflict(l,name) do nothing",
                (
                    l,
                    "合伙人 %03d" % (j + 1),
                    s,
                    "有合同" if j < 12 else "无合同",
                    "已确认" if j < 12 else ("争议" if j >= 117 else "未确认"),
                    "名册占位，未补齐合同/占股/入股日" if j >= 12 else None,
                ),
            )
            if j < 12:
                # 119 仅为名册；分润基数只限「有合同+已确认」——样例保留 12 家有合同且已确认
                c.execute(
                    "insert into contract(l,p,s,partner,rate,floor_amt,threshold,extra,contract_no,confirmed,signed_date,min_return,tail_owner,carry_months) values(%s,%s,%s,%s,%s,%s,%s,%s,%s,true,%s,%s,%s,%s)",
                    (
                        l,
                        p,
                        s,
                        "合伙人 %03d" % (j + 1),
                        20 + j % 4 * 5,
                        1200 if j % 3 == 0 else 0,
                        18000 if j % 3 == 1 else 0,
                        5 if j % 3 == 1 else 0,
                        "HT2026%03d" % (j + 1),
                        date(2026, 1, 1),
                        20000,
                        "门店",
                        0,
                    ),
                )
        for i in range(count):
            s = "MF%03d" % (i + 1)
            for part in range(3):
                day = (i * 3 + part) % days + 1
                scale = [74, 88, 64, 95, 122, 86, 102, 77, 94, 135, 114, 92][month - 1]
                if month == 12:
                    scale = [
                        60,
                        83,
                        78,
                        115,
                        91,
                        85,
                        62,
                        88,
                        136,
                        104,
                        92,
                        118,
                        83,
                        69,
                        108,
                        96,
                        134,
                        155,
                        119,
                        97,
                        116,
                        90,
                        108,
                        144,
                        132,
                    ][day - 1]
                inc = r.randint(6500, 29000) * scale
                cost = inc * r.randint(56, 91) // 100 if i % 33 else inc * 110 // 100
                book = inc * 26 // 100
                fee = book * (3 if i % 2 else 6) // 100
                a = inc * 52 // 100
                b = inc * 14 // 100
                ex = [cost * k // 100 for k in (36, 28, 19, 8, 5)]
                add(
                    day,
                    s,
                    "门店营收及费用归集 · %02d 日" % day,
                    [
                        ("6001", -a),
                        ("6002", -book),
                        ("6003", -b),
                        ("6051", -(inc - a - book - b)),
                        *zip(["6401", "6402", "6403", "6601", "6602"], ex),
                        ("6603", cost - sum(ex) - fee),
                        ("6604", fee),
                        ("1002", inc - cost),
                    ],
                )
        if month == 12:
            for i, title in enumerate(
                [
                    "门店设备维护费",
                    "冬季阅读节推广费",
                    "图书采购入库",
                    "商场租金结算",
                    "门店水电费",
                    "办公用品采购",
                    "咖啡原料采购",
                    "会员活动物料",
                ]
            ):
                amt = r.randint(35000, 900000)
                add(
                    25,
                    "MF%03d" % (i + 1),
                    title,
                    [
                        (
                            [
                                "6602",
                                "6601",
                                "1405",
                                "6403",
                                "6403",
                                "6602",
                                "1405",
                                "6601",
                            ][i],
                            amt,
                        ),
                        ("1002", -amt),
                    ],
                    ["待审核", "待过账", "草稿"][i % 3],
                )
            for j, cat in enumerate(["审批", "发票", "资产", "工资"]):
                for i in range(6):
                    c.execute(
                        "insert into inbox values(%s,%s,%s,%s,%s,%s,%s,%s)",
                        (
                            l,
                            p,
                            cat,
                            f"MF-{j + 1}2026120{i + 1}",
                            ["推广费用报销", "采购专票", "商用咖啡机", "伙伴工资汇总"][
                                j
                            ],
                            r.randint(3800, 14000),
                            [0, 240, 1200, 820][j],
                            f"MF00{i + 1}",
                        ),
                    )
    for table, cols, rows in [
        ("voucher", "id,l,p,n,dt,s,memo,source,maker,reviewer,poster,status", vs),
        ("entry", "l,v,seq,code,amt", es),
    ]:
        with c.cursor().copy(f"copy {table}({cols}) from stdin") as cp:
            for row in rows:
                cp.write_row(row)
    c.execute("select setval('voucher_id_seq',%s)", (vid,))
    c.execute("set constraints all immediate")
    for m in range(1, 12):
        p = f"2026-{m:02d}"
        make_batch(c, l, p, "样例导入")
        c.execute(
            "update period set step=%s,closed=%s where l=%s and p=%s",
            (15 if m < 11 else 10, m < 11, l, p),
        )
        c.execute(
            "insert into receipt(l,p,s,partner,paid,note,actor) select l,p,x->>'s',x->>'partner',(x->>'due')::numeric,'样例回单','样例导入' from batch, jsonb_array_elements(doc->'shares') x where l=%s and p=%s and (%s<11 or x->>'s'<'MF112')",
            (l, p, m),
        )
    # 2026-12 sample records for invoice / fixed asset / payroll modules (not posted to GL)
    for i in range(8):
        d = "销项" if i < 4 else "进项"
        amt = D(str([128000, 86000, 42000, 156000, 35000, 22000, 68000, 54000][i]))
        rate = D(str([13, 13, 6, 13, 13, 6, 13, 9][i]))
        tax = rnd(amt * rate / 100)
        c.execute(
            "insert into invoice(l,p,direction,num,code,dt,partner,amount,tax_rate,tax,total,memo) values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (
                l,
                "2026-12",
                d,
                f"2612{i + 1:04d}",
                f"044002{20261200 + i}",
                date(2026, 12, 5 + i),
                ["杭州万象城店客户", "企业团购客户", "咖啡会员客户", "图书批发客户", "设备供应商", "图书供应商", "咖啡原料供应商", "物业服务商"][i],
                amt,
                rate,
                tax,
                amt + tax,
                ["门店零售收入", "企业团购", "餐饮服务", "图书销售", "咖啡机采购", "图书采购", "原料采购", "门店物业"][i],
            ),
        )
    for i, (code, title, cat, s, acq, orig, salvage, life) in enumerate(
        [
            ("FA001", "商用咖啡机", "设备", "MF001", "2024-06-01", "68000", 5, 60),
            ("FA002", "门店收银系统", "电子设备", "MF002", "2025-01-01", "32000", 5, 36),
            ("FA003", "书架与陈列柜", "家具", "MF003", "2024-09-15", "85000", 5, 120),
            ("FA004", "中央空调设备", "设备", "MF004", "2025-05-01", "156000", 5, 120),
            ("FA005", "门店监控系统", "电子设备", "MF005", "2025-08-01", "28000", 5, 36),
            ("FA006", "咖啡制作台", "家具", "MF006", "2026-03-01", "42000", 5, 60),
        ]
    ):
        c.execute(
            "insert into asset(l,code,title,category,s,acquired,original,salvage_rate,life_months) values(%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (l, code, title, cat, s, date.fromisoformat(acq), D(orig), D(str(salvage)), life),
        )
    for i, (s, name, gross, social, special) in enumerate(
        [
            ("MF001", "张伟", "9200", "680", "1500"),
            ("MF001", "李娜", "7600", "560", "1000"),
            ("MF002", "王强", "8600", "620", "0"),
            ("MF002", "赵敏", "7200", "520", "2000"),
            ("MF003", "陈晨", "9800", "720", "1000"),
            ("MF003", "刘洋", "6800", "480", "0"),
        ]
    ):
        g, so, sp = D(gross), D(social), D(special)
        tax = payroll_tax(c, l, "2026-12", name, g, so, sp)
        emp = c.execute("select id,grade from employee where l=%s and name=%s", (l, name)).fetchone()
        c.execute(
            "insert into payroll(l,p,s,employee,gross,social,special,tax,net,employee_id,grade,hours) values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (l, "2026-12", s, name, g, so, sp, tax, g - so - tax, emp["id"] if emp else None, emp["grade"] if emp else None, 176),
        )
    # 会员卡样例：本金/赠送/押金，先本金后赠送
    for i, (s, card_no, principal, gift, deposit) in enumerate(
        [
            ("MF001", "MC-0001", "5000", "500", "200"),
            ("MF002", "MC-0002", "3000", "300", "200"),
            ("MF003", "MC-0003", "800", "800", "200"),
        ]
    ):
        c.execute(
            "insert into member_card(l,s,card_no,principal,gift,deposit,status,joined_at) values(%s,%s,%s,%s,%s,%s,'正常',%s)",
            (l, s, card_no, D(principal), D(gift), D(deposit), date(2025, 1, 1)),
        )
    log(c, l, "系统", "初始化模拟账套", vid)


def compute(c, l, p):
    ac = c.execute(
        """select a.id,a.title,a.kind,
coalesce(sum(e.amt) filter(where v.p<%s),0)
 + coalesce((select o.amt from opening o where o.l=%s and o.p=%s and o.code=a.id),0) opening,
 coalesce(sum(e.amt) filter(where v.p=%s and e.amt>0 and v.source<>'结转'),0) dr,
 coalesce(-sum(e.amt) filter(where v.p=%s and e.amt<0 and v.source<>'结转'),0) cr,
 coalesce(sum(e.amt) filter(where v.p=%s and e.amt>0 and v.source='结转'),0) cdr,
 coalesce(-sum(e.amt) filter(where v.p=%s and e.amt<0 and v.source='结转'),0) ccr
 from account a left join entry e on e.l=a.l and e.code=a.id left join voucher v on v.id=e.v and v.status='已过账' where a.l=%s group by a.l,a.id order by a.id""",
        (p, l, p, p, p, p, p, l),
    ).fetchall()
    for x in ac:
        x["balance"] = x["opening"] + x["dr"] - x["cr"] + x["cdr"] - x["ccr"]
    stores = c.execute(
        """select t.*,coalesce(z.income,0) income,coalesce(z.cost,0) cost,coalesce(z.qty,0) qty,z.detail from store t left join (
 select s,sum(case when kind='收入' then -amt else 0 end) income,sum(case when kind='支出' then amt else 0 end) cost,sum(cnt) qty,jsonb_object_agg(code,amt::text) detail from (
 select v.s,a.kind,e.code,sum(e.amt) amt,count(*) cnt from voucher v join entry e on e.v=v.id join account a on a.id=e.code and a.l=e.l where v.l=%s and v.p=%s and v.status='已过账' and v.source<>'结转' group by v.s,a.kind,e.code) q group by s) z on t.id=z.s where t.l=%s and opened<(%s::date + interval '1 month') order by t.id""",
        (l, p, l, p + "-01"),
    ).fetchall()
    profits = {}
    for x in stores:
        x["profit"] = profits[x["id"]] = x["income"] - x["cost"]
        x["old"] = (
            x["opened"] <= date(2025, 1, 1)
            and x["id"] not in "MF001 MF009 MF019 MF020 MF030 MF048".split()
        )
    shares = c.execute(
        "select * from contract where l=%s and p=%s and confirmed=true order by s,partner",
        (l, p),
    ).fetchall()
    tiers = {}
    for t in c.execute(
        "select * from contract_tier where l=%s and p=%s order by s,partner,seq", (l, p)
    ).fetchall():
        tiers.setdefault((t["s"], t["partner"]), []).append(t)
    for x in shares:
        a = max(0, profits[x["s"]])
        x["profit"] = profits[x["s"]]
        extra_due = rnd(
            sum(
                max(D(0), a - D(t["threshold"])) * D(t["rate"]) / 100
                for t in tiers.get((x["s"], x["partner"]), [])
            )
        )
        x["due"] = max(
            x["floor_amt"],
            rnd((a * x["rate"] + max(0, a - x["threshold"]) * x["extra"]) / 100)
            + extra_due,
        )
        x["tiers"] = tiers.get((x["s"], x["partner"]), [])
    income = sum(x["income"] for x in stores)
    cost = sum(x["cost"] for x in stores)

    def balance(k):
        return sum(x["balance"] for x in ac if x["kind"] == k)

    cash = [x for x in ac if x["id"] in ("1001", "1002")]
    summary = dict(
        income=income,
        cost=cost,
        profit=income - cost,
        cash=sum(x["balance"] for x in cash),
        start=sum(x["opening"] for x in cash),
        assets=balance("资产"),
        debt=-balance("负债"),
        equity=-balance("权益") - balance("收入") - balance("支出"),
        due=sum(x["due"] for x in shares),
    )
    require(
        summary["assets"] == summary["debt"] + summary["equity"]
        and sum(x["dr"] - x["cr"] + x["cdr"] - x["ccr"] for x in ac) == 0
        and income - cost
        == sum(x["cr"] - x["dr"] for x in ac if x["kind"] in ("收入", "支出")),
        "试算或报表勾稽不平",
    )
    return dict(accounts=ac, stores=stores, shares=shares, summary=summary)


def make_batch(c, l, p, user):
    doc = json.loads(json.dumps(compute(c, l, p), default=str))
    c.execute(
        "insert into batch(l,p,actor,digest,doc) values(%s,%s,%s,%s,%s)",
        (l, p, user, digest(doc), Jsonb(doc)),
    )


def migrate(c):
    c.execute((ROOT / "schema.sql").read_text())
    for row in c.execute("select id from ledger").fetchall():
        for kind, codes in accounts.items():
            for x in codes.split():
                a, t = acct_parts(x)
                c.execute(
                    "insert into account(l,id,title,kind) values(%s,%s,%s,%s) on conflict(l,id) do nothing",
                    (row["id"], a, t, kind),
                )
        # Preserve legacy contracts as confirmed so existing books keep working.
        # contract 在 V1 带 append-only 触发器，迁移窗口内临时摘除，补完即恢复。
        c.execute("drop trigger if exists protect on contract")
        c.execute(
            "update contract set confirmed=true,"
            "contract_no=coalesce(contract_no,'历史合同-'||p||'-'||s||'-'||partner),"
            "min_return=coalesce(min_return,0),tail_owner=coalesce(tail_owner,'门店'),"
            "carry_months=coalesce(carry_months,0) "
            "where l=%s and confirmed is not true",
            (row["id"],),
        )
        c.execute(
            "create or replace trigger protect before update or delete on contract "
            "for each row execute function immutable()"
        )
        # seed governed registries for existing books once
        if not c.execute("select 1 from metric_registry where l=%s", (row["id"],)).fetchone():
            seed_registry(c, row["id"])
        if not c.execute("select 1 from payroll_grade where l=%s", (row["id"],)).fetchone():
            seed_grades(c, row["id"])


def init():
    with db() as c:
        c.execute("select pg_advisory_xact_lock(158934)")
        if not c.execute("select to_regclass('public.ledger') t").fetchone()["t"]:
            c.execute((ROOT / "schema.sql").read_text())
            if (DATA / "accounts.json").exists():
                create_book(c, "独立试算账套")
            else:
                seed(c)
        else:
            migrate(c)


if __name__ == "__main__":
    init()
