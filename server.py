import base64, secrets, re, time, json, os, threading, subprocess, shutil, calendar, csv, io
from datetime import datetime, date
from pathlib import Path
from collections import defaultdict
from decimal import Decimal as D
from fastapi import FastAPI, Request, Response
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from engine import *
from excel import workbook, sheets, read_excel, template, quote, reconcile, quality_sheets

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
ALLOWED_HOSTS = [x.strip() for x in os.getenv("ASTRAEA_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver").split(",") if x.strip()]
app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)
authfile = DATA / "accounts.json"
protected = (authfile.exists() or os.getenv("ASTRAEA_SECURE") == "1") and os.getenv("ASTRAEA_TEST") != "1"
cookie_name = "astraea_private" if protected else "astraea_demo"
failed = defaultdict(list)
settingsfile = DATA / "settings.json"
authlock = threading.Lock()
DEFAULT_SETTINGS = {
    "org_name": "示例连锁书店",
    "default_book": 0,
    "session_timeout": 30,
    "login_max_fail": 5,
    "lock_minutes": 5,
    "password_min_length": 8,
    "password_need_letter_digit": True,
    "password_expire_days": 90,
    "password_history": 3,
    "auto_backup": True,
    "backup_hour": 2,
    "offsite_dir": "",
    "last_restore_drill": "",
}


def get_settings():
    base = dict(DEFAULT_SETTINGS)
    try:
        if settingsfile.is_file():
            raw = json.loads(settingsfile.read_text())
            if isinstance(raw, dict):
                for k in base:
                    if k in raw:
                        base[k] = raw[k]
    except (OSError, ValueError):
        pass
    for k in (
        "default_book",
        "session_timeout",
        "login_max_fail",
        "lock_minutes",
        "password_min_length",
        "password_expire_days",
        "password_history",
        "backup_hour",
    ):
        try:
            base[k] = int(base[k])
        except (TypeError, ValueError):
            base[k] = DEFAULT_SETTINGS[k]
    base["org_name"] = str(base.get("org_name") or DEFAULT_SETTINGS["org_name"])
    base["offsite_dir"] = str(base.get("offsite_dir") or "").strip()
    base["last_restore_drill"] = str(base.get("last_restore_drill") or "")
    base["password_need_letter_digit"] = bool(base["password_need_letter_digit"])
    base["auto_backup"] = bool(base.get("auto_backup"))
    if not (0 <= base["password_expire_days"] <= 3650):
        base["password_expire_days"] = DEFAULT_SETTINGS["password_expire_days"]
    if not (0 <= base["password_history"] <= 10):
        base["password_history"] = DEFAULT_SETTINGS["password_history"]
    if not (0 <= base["backup_hour"] <= 23):
        base["backup_hour"] = DEFAULT_SETTINGS["backup_hour"]
    return base


def save_settings(value):
    tmp = settingsfile.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=1))
    os.chmod(tmp, 0o600)
    os.replace(tmp, settingsfile)


def write_accounts(data):
    with authlock:
        tmp = authfile.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1))
        os.chmod(tmp, 0o600)
        os.replace(tmp, authfile)


def get_account(account):
    users = load_users() or {}
    return users.get(account) if account else None


def is_admin(account):
    user = get_account(account) or {}
    return bool(user.get("is_admin")) and user.get("active", True) is not False


def account_scope(account):
    """返回 None=全部门店；否则返回允许的门店代码集合。"""
    user = get_account(account) or {}
    if str(user.get("data_scope") or "all") != "custom":
        return None
    raw = user.get("stores") or []
    if isinstance(raw, str):
        raw = re.split(r"[,，\s]+", raw)
    return {str(x).strip() for x in raw if str(x).strip()}


def password_problem(pw):
    s = get_settings()
    if len(pw or "") < s["password_min_length"]:
        return f"密码至少 {s['password_min_length']} 位"
    if s["password_need_letter_digit"] and not (
        re.search(r"[A-Za-z]", pw or "") and re.search(r"\d", pw or "")
    ):
        return "密码需同时包含字母和数字"
    return ""


def password_changed_at(user):
    raw = (user or {}).get("password_changed_at") or (user or {}).get("created_at")
    if not raw:
        return None
    try:
        return datetime.fromisoformat(str(raw).replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


def password_expired(user):
    days = get_settings()["password_expire_days"]
    if days <= 0:
        return False
    changed = password_changed_at(user)
    return bool(changed and (datetime.now() - changed).days >= days)


def password_reused(username, pw, users):
    user = (users or {}).get(username) or {}
    hashes = [user.get("hash")] + list(user.get("password_history") or [])
    for old_hash in hashes:
        if not old_hash:
            continue
        try:
            PasswordHasher().verify(old_hash, pw)
            return True
        except VerifyMismatchError:
            continue
    return False


def remember_password(username, user, old_hash=None):
    keep = max(0, get_settings()["password_history"])
    history = list(user.get("password_history") or [])
    if old_hash:
        history.insert(0, old_hash)
    user["password_history"] = history[:keep] if keep else []
    user["password_changed_at"] = datetime.now().isoformat(timespec="seconds")


def record_login(account):
    if not account or not authfile.is_file():
        return
    try:
        data = json.loads(authfile.read_text())
        user = (data.get("users") or {}).get(account)
        if user:
            user["last_login"] = datetime.now().isoformat(timespec="seconds")
            write_accounts(data)
    except (OSError, ValueError):
        pass


def dump_database(prefix="astraea"):
    pg = shutil.which("pg_dump") or "/opt/homebrew/opt/postgresql@16/bin/pg_dump"
    if not os.path.isfile(pg):
        raise RuntimeError("备份工具 pg_dump 不可用")
    bdir = DATA / "backups"
    bdir.mkdir(mode=0o700, parents=True, exist_ok=True)
    name = f"{prefix}_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".dump"
    out = bdir / name
    subprocess.run(
        [
            pg,
            "-h",
            str(DATA / "db"),
            "-p",
            "55487",
            "-U",
            "astraea",
            "-Fc",
            "-f",
            str(out),
            os.getenv("ASTRAEA_DB", "postgres"),
        ],
        check=True,
        capture_output=True,
        timeout=120,
    )
    off = str(get_settings().get("offsite_dir") or "").strip()
    if off:
        odir = Path(off).expanduser()
        odir.mkdir(mode=0o700, parents=True, exist_ok=True)
        shutil.copy2(out, odir / name)
    return name, out.stat().st_size


def auto_backup_tick():
    s = get_settings()
    if not s.get("auto_backup"):
        return
    now = datetime.now()
    if now.hour < s["backup_hour"]:
        return
    mark = DATA / "auto_backup_day.txt"
    today = now.strftime("%Y-%m-%d")
    try:
        if mark.is_file() and mark.read_text().strip() == today:
            return
    except OSError:
        pass
    name, size = dump_database("auto")
    mark.write_text(today)
    try:
        with db() as c:
            for row in c.execute("select id from ledger order by id").fetchall():
                log(c, row["id"], "系统", "自动备份", f"{name} · {size}")
    except Exception:
        pass


def backup_scheduler():
    while True:
        try:
            auto_backup_tick()
        except Exception as exc:
            print("auto backup failed:", exc, flush=True)
        time.sleep(300)


@app.middleware("http")
async def guard(req: Request, call_next):
    if req.method == "POST":
        if req.headers.get("x-astraea") != "1" or req.headers.get(
            "origin", str(req.base_url).rstrip("/")
        ) != str(req.base_url).rstrip("/"):
            return Response(status_code=403)
        if (
            "content-length" not in req.headers
            or int(req.headers["content-length"]) > 8000000
        ):
            return Response(status_code=413)
    res = await call_next(req)
    res.headers.update(
        {
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; object-src 'none'",
        }
    )
    return res


def load_users():
    if not authfile.is_file():
        return None
    data = json.loads(authfile.read_text())
    users = data.get("users") if isinstance(data, dict) else None
    return users if isinstance(users, dict) and users else None


def session(c, r, b, res, op):
    token = digest(r.cookies.get(cookie_name, ""))
    if protected:
        require(authfile.is_file(), "岗位配置缺失，服务暂停", 503)
    if op == "logout":
        c.execute("delete from sessions where token=%s", (token,))
        res.delete_cookie(cookie_name)
        return {}
    if op == "login":
        users = load_users() if protected else None
        account = str(b.get("account") or "").strip()
        role = b.get("role")
        settings_now = get_settings()
        if protected:
            key = ("acct:" + account) if users else role
            now = time.time()
            lock_seconds = settings_now["lock_minutes"] * 60
            failed[key] = [t for t in failed[key] if now - t < lock_seconds]
            require(
                len(failed[key]) < settings_now["login_max_fail"],
                f"请{settings_now['lock_minutes']}分钟后再试",
                429,
            )
            try:
                if users:
                    require(account in users, "账号或密码不正确", 403)
                    user = users[account]
                    require(user.get("active", True) is not False, "账号已停用，请联系管理员", 403)
                    role = user["role"]
                    require(role in roles, "岗位无效")
                    PasswordHasher().verify(
                        user["hash"], str(b.get("password") or "")
                    )
                else:
                    require(role in roles, "岗位无效")
                    PasswordHasher().verify(
                        json.loads(authfile.read_text())[role],
                        str(b.get("password") or ""),
                    )
            except VerifyMismatchError:
                failed[key].append(now)
                require(False, "账号或密码不正确" if users else "口令不正确", 403)
            failed[key] = []
        else:
            require(role in roles, "岗位无效")
        timeout_min = settings_now["session_timeout"]
        c.execute(
            "delete from sessions where token=%s or touched<now()-(%s * interval '1 minute')",
            (token, timeout_min),
        )
        key = secrets.token_urlsafe(40)
        sid = secrets.token_hex(6)
        expired = bool(users and password_expired(users.get(account) or {}))
        c.execute(
            "insert into sessions(token,actor,account,sid,ip,ua,created) values(%s,%s,%s,%s,%s,%s,now())",
            (
                digest(key),
                role,
                account if users else None,
                sid,
                r.client.host,
                str(r.headers.get("user-agent") or "")[:200],
            ),
        )
        res.set_cookie(cookie_name, key, httponly=True, samesite="strict")
        record_login(account if users else None)
        log(
            c,
            1,
            role,
            "登录",
            r.client.host + (f" · {account}" if users and account else ""),
        )
        return {
            "role": role,
            "account": account if users else None,
            "sid": sid,
            "password_expired": expired,
        }
    timeout_min = get_settings()["session_timeout"]
    row = c.execute(
        "update sessions set touched=now() where token=%s and touched>now()-(%s * interval '1 minute') returning actor,account,sid",
        (token, timeout_min),
    ).fetchone()
    if row and not row.get("sid"):
        fresh_sid = secrets.token_hex(6)
        c.execute("update sessions set sid=%s where token=%s", (fresh_sid, token))
        row = dict(row)
        row["sid"] = fresh_sid
    if op == "mode":
        latest = c.execute("select coalesce(max(id),1) as id from ledger").fetchone()
        default_book = get_settings()["default_book"]
        if default_book and c.execute("select 1 from ledger where id=%s", (default_book,)).fetchone():
            book_id = default_book
        else:
            book_id = latest["id"]
        acct = row and row.get("account")
        return dict(
            demo=not protected,
            role=row and row["actor"],
            roles=roles,
            book=book_id,
            account_login=bool(protected and load_users()),
            account=acct,
            admin=bool(acct and is_admin(acct)),
            org_name=get_settings()["org_name"],
            sid=row and row.get("sid"),
            password_expired=bool(acct and password_expired(get_account(acct) or {})),
        )
    require(row, "请重新登录", 401)
    r.state.account = row.get("account")
    r.state.sid = row.get("sid")
    return row["actor"]


def lines(c, l, v):
    return c.execute(
        "select code,amt,dim from entry where v=%s and l=%s order by seq", (v, l)
    ).fetchall()


def write(c, l, p, u, b, rev=None, fp=None, check=False, account=None):
    memo = b["memo"].strip()
    s = b["s"]
    scope = account_scope(account)
    if scope is not None:
        require(s in scope, "当前账号无权操作该门店", 403)
    dt = date.fromisoformat(b["dt"])
    src = b.get("source", "手工")
    ap = (b.get("approval") or "").strip() or None
    require(0 < len(memo) <= 180 and str(dt)[:7] == p, "请核对摘要和会计期间")
    require(
        src in ("手工", "审批", "Excel", "红冲", "期初", "日结", "折旧", "工资", "发票", "结转")
        and (src != "红冲" or rev),
        "来源不正确",
    )
    require(
        ap or (src != "审批" and "#approval" not in memo.lower() or rev is not None),
        "审批类凭证必须填写审批号",
    )
    require(
        not ap
        or len(ap) <= 80
        and not c.execute(
            "select 1 from voucher where l=%s and approval=%s", (l, ap)
        ).fetchone(),
        "审批号已使用或过长",
    )
    require(
        c.execute(
            "select 1 from store where l=%s and id=%s and opened<=%s", (l, s, dt)
        ).fetchone(),
        "门店无效或尚未开业",
    )
    codes = {x["id"] for x in c.execute("select id from account where l=%s", (l,))}
    entries = []
    for j, x in enumerate(b["lines"]):
        a = money(x["amt"])
        dim = x.get("dim", {})
        require(
            isinstance(dim, dict)
            and all(
                k in ["部门", "员工", "合伙人", "客商", "项目", "渠道", "费用类型"]
                and isinstance(v, str)
                and len(v) <= 60
                for k, v in dim.items()
            ),
            "辅助项无效",
        )
        require(x["code"] in codes and a, "请检查科目及非零金额")
        entries.append((j, x["code"], a, Jsonb(dim)))
    require(
        2 <= len(entries) <= 120 and sum(x[2] for x in entries) == 0,
        "借贷必须平衡，至少两行",
    )
    if ap:
        item = c.execute(
            "select * from inbox where l=%s and num=%s and category in ('审批','工资')",
            (l, ap),
        ).fetchone()
        if item:
            require(
                item["p"] == p
                and item["s"] == s
                and item["amt"] == sum(t[2] for t in entries if t[2] > 0),
                "事项期间、门店或金额不符",
            )
    if check:
        return
    status = "草稿" if b.get("draft") else "待审核"
    v = c.execute(
        """insert into voucher(l,p,n,dt,s,memo,source,approval,rev,maker,status,fingerprint)
 select %s,%s,coalesce(max(n),0)+1,%s,%s,%s,%s,%s,%s,%s,%s,%s from voucher where l=%s and p=%s returning id,n""",
        (l, p, dt, s, memo, src, ap, rev, u, status, fp, l, p),
    ).fetchone()
    c.cursor().executemany(
        "insert into entry(l,v,seq,code,amt,dim) values(%s,%s,%s,%s,%s,%s)",
        [(l, v["id"], *x) for x in entries],
    )
    if b.get("file"):
        data = base64.b64decode(b["file"], validate=True)
        require(
            len(data) <= 5000000
            and data.startswith((b"%PDF-", b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")),
            "仅支持 5 MB 以内 PDF、PNG 或 JPG",
        )
        ext = (
            "pdf"
            if data.startswith(b"%PDF")
            else "png"
            if data.startswith(b"\x89")
            else "jpg"
        )
        c.execute(
            "insert into filedata values(%s,%s,%s,%s,%s)",
            (l, v["id"], f"凭证-{v['id']}." + ext, digest(data), data),
        )
    log(c, l, u, "制单", f"{p} 记-{v['n']} · {memo} · {status}")
    return v


def reserved(c, l, p):
    return c.execute(
        """select coalesce(sum(i.amt),0) hold from inbox i
 where i.l=%s and i.p=%s and i.category='审批' and coalesce(i.flow_type,'费用')='费用' and not exists
 (select 1 from voucher v where v.l=i.l and v.approval=i.num and v.status in ('已过账','已作废'))""",
        (l, p),
    ).fetchone()["hold"]


def spent(c, l, p):
    return c.execute(
        """select coalesce(sum(e.amt),0) used from voucher v join entry e on e.v=v.id
 join account a on a.l=e.l and a.id=e.code where a.kind='支出' and v.l=%s and v.p=%s and v.status='已过账'""",
        (l, p),
    ).fetchone()["used"]


def invoice_stats(c, l, p):
    r = c.execute(
        """select coalesce(sum(amount) filter(where direction='销项'),0) output_amount,
coalesce(sum(tax) filter(where direction='销项'),0) output_tax,
coalesce(sum(total) filter(where direction='销项'),0) output_total,
count(*) filter(where direction='销项') output_count,
coalesce(sum(amount) filter(where direction='进项'),0) input_amount,
coalesce(sum(tax) filter(where direction='进项'),0) input_tax,
coalesce(sum(total) filter(where direction='进项'),0) input_total,
count(*) filter(where direction='进项') input_count
from invoice where l=%s and p=%s and status='正常'""",
        (l, p),
    ).fetchone()
    r["payable"] = rnd(r["output_tax"] - r["input_tax"])
    return r


def asset_rows(c, l, p):
    end = period_bounds(p)[1]
    rows = c.execute(
        """select a.*,coalesce((select sum(d.amount) from depreciation d where d.l=a.l and d.asset=a.id and d.p<=%s),0) accum,
coalesce((select count(*) from depreciation d where d.l=a.l and d.asset=a.id and d.p<=%s),0) dep_months
from asset a where a.l=%s and a.acquired<=%s order by a.code""",
        (p, p, l, end),
    ).fetchall()
    for x in rows:
        base = rnd(D(x["original"]) * (100 - D(x["salvage_rate"])) / 100)
        x["base"] = base
        x["accum"] = D(x["accum"])
        x["net"] = x["original"] - x["accum"]
        left = max(D(0), base - x["accum"])
        monthly = rnd(base / D(x["life_months"]))
        x["monthly"] = min(monthly, left)
    return rows


def node_rows(c, l, p, pr):
    ev = {r["step"]: r for r in c.execute("select * from node_evidence where l=%s and p=%s", (l, p)).fetchall()}
    confirms = {}
    for r in c.execute("select * from node_confirm where l=%s and p=%s order by step,ts", (l, p)).fetchall():
        confirms.setdefault(r["step"], []).append(r)
    out = []
    for i in range(1, 16):
        e = ev.get(i)
        if e:
            row = dict(e)
        elif pr["step"] >= i:
            row = dict(step=i, due_day=NODE_DUE[i - 1], owner=NODE_OWNER[i - 1],
                       evidence="样例导入：初始化历史节点快照", evidence_sha="-", status="已完成",
                       reason_code="样例导入", actor="样例导入", ts=None)
        else:
            row = dict(step=i, due_day=NODE_DUE[i - 1], owner=NODE_OWNER[i - 1],
                       evidence="", evidence_sha="", status="未开始" if i > pr["step"] + 1 else "待确认",
                       reason_code="", actor="", ts=None)
        row["name"] = NODE_NAMES[i - 1]
        row["confirms"] = confirms.get(i, [])
        out.append(row)
    return out


def budget_info(c, l, p, pr):
    b = D(pr["budget"])
    used = D(spent(c, l, p))
    hold = D(reserved(c, l, p))
    return dict(budget=b, spent=used, reserved=hold, available=b - used - hold,
                rate=rnd(used / b * 100) if b > 0 else None,
                over=used + hold > b)


def invoice_reconcile(c, l, p):
    stats = invoice_stats(c, l, p)
    doc = compute(c, l, p)
    acc = next((x for x in doc["accounts"] if x["id"] == "222103"), None)
    actual = rnd(-D(acc["balance"])) if acc else D(0)
    carry = c.execute("select * from invoice_carry where l=%s and p=%s", (l, p)).fetchone()
    diff = rnd(actual - D(stats["payable"]))
    return dict(payable=stats["payable"], carried=actual, diff=diff,
                voucher=carry["voucher"] if carry else None,
                status="已结转" if carry and diff == 0 else ("已结转有差异" if carry else "待结转"))


def recon(c, l, p, u=None, save=True):
    doc = compute(c, l, p)
    tb = sheets(doc)
    sr = tb["月度报表"][1:]
    summary = {str(r[0]): D(r[1]) for r in tb["月度汇总表"][1:]}
    cat_income = sum((D(r[3]) for r in tb["月类别数据汇总"][1:] if r[0] == "收入"), D(0))
    cat_cost = sum((D(r[3]) for r in tb["月类别数据汇总"][1:] if r[0] == "支出"), D(0))
    shr = tb["门店分润转账明细表"][1:]
    share_stores = len({(str(r[0]), str(r[1])) for r in shr})
    contract_stores = c.execute(
        "select count(*) c from (select distinct s,partner from contract where l=%s and p=%s) x",
        (l, p),
    ).fetchone()["c"]
    led = c.execute(
        "select coalesce(sum(case when a.kind='收入' then -e.amt else 0 end),0) inc,"
        "coalesce(sum(case when a.kind='支出' then e.amt else 0 end),0) cost "
        "from entry e join voucher v on v.l=e.l and v.id=e.v "
        "join account a on a.l=e.l and a.id=e.code "
        "where v.l=%s and v.p=%s and v.status='已过账' and a.kind in ('收入','支出')",
        (l, p),
    ).fetchone()
    sql_inc, sql_cost = D(led["inc"]), D(led["cost"])
    sums = dict(
        store_income=sum((D(r[3]) for r in sr), D(0)),
        store_profit=sum((D(r[5]) for r in sr), D(0)),
        share_due=sum((D(r[7]) for r in shr), D(0)),
    )
    rules = [
        ("R1", "月度报表门店营收合计=总账收入（SQL）", sums["store_income"], sql_inc),
        ("R2", "月度报表门店净利合计=总账收支净额（SQL）", sums["store_profit"], sql_inc - sql_cost),
        ("R3", "月类别汇总收入净额=月度汇总表营业收入", cat_income, summary["营业收入"]),
        ("R4", "月类别汇总支出净额=月度汇总表营业支出", cat_cost, summary["营业支出"]),
        ("R5", "分润明细应转合计=月度汇总应分润", sums["share_due"], summary["应分润"]),
        ("R6", "分润明细(店,合伙人)=全部合同(店,合伙人)", D(share_stores), D(contract_stores)),
    ]
    out = []
    for code, name, left, right in rules:
        dlt = rnd(left - right)
        out.append(dict(code=code, rule=name, left=str(rnd(left)), right=str(rnd(right)),
                        diff=str(dlt), ok=dlt == 0))
    bad = sum(1 for x in out if not x["ok"])
    dg = digest(doc)
    if save:
        c.execute(
            "insert into recon_run(l,p,digest,rules,diff,status,actor) values(%s,%s,%s,%s,%s,%s,%s)",
            (l, p, dg, Jsonb(out), bad, "通过" if bad == 0 else "差异", u or "系统"),
        )
        log(c, l, u or "系统", "四表勾稽", f"{p} diff={bad} {dg[:12]}")
    return dict(digest=dg, rules=out, diff=bad, status="通过" if bad == 0 else "差异")


def recalc_rows(c, l, p):
    return c.execute(
        "select * from recalc_batch where l=%s and p=%s order by id desc limit 20", (l, p)
    ).fetchall()


def member_refund_info(c, l, card):
    last = c.execute(
        "select * from member_tx where l=%s and card=%s and kind='充值' and effective=true order by id desc limit 1",
        (l, card["id"]),
    ).fetchone()
    if last:
        discounts = c.execute(
            "select coalesce(sum(discount),0) x from member_tx where l=%s and card=%s and kind='消费' and id>%s",
            (l, card["id"], last["id"]),
        ).fetchone()["x"]
    else:
        discounts = D(0)
    principal = D(card["principal"])
    refund = max(D(0), rnd(principal - D(discounts)))
    return dict(last_effective=last["id"] if last else None,
                last_effective_at=str(last["ts"]) if last else None,
                discounts_after=rnd(D(discounts)), principal=principal,
                gift=D(card["gift"]), deposit=D(card["deposit"]),
                refundable=refund, negative_clamped=principal - D(discounts) < 0,
                status=card["status"])


def artifact(c, l, p, u, kind, name, raw, meta=None):
    data = raw if isinstance(raw, bytes) else json.dumps(raw, sort_keys=True, ensure_ascii=False, default=str).encode()
    dg = hashlib.sha256(data).hexdigest()
    c.execute(
        "insert into artifact(l,p,kind,name,sha256,meta,actor) values(%s,%s,%s,%s,%s,%s,%s)",
        (l, p, kind, name[:180], dg, Jsonb(meta or {}), u),
    )
    log(c, l, u, "物证归档", f"{kind} {name[:80]} {dg[:16]}")
    return dict(sha256=dg, name=name)


def bank_summary(c, l, p, doc=None):
    acct = (doc or {}).get("accounts") or []
    book = next((x for x in acct if x["id"] == "1002"), None)
    if book is None:
        doc = doc or compute(c, l, p)
        book = next((x for x in (doc.get("accounts") or []) if x["id"] == "1002"), None)
    book_balance = book["balance"] if book else D("0")
    last = c.execute(
        "select balance,dt from bank_tx where l=%s and p=%s and balance is not null order by dt desc,id desc limit 1",
        (l, p),
    ).fetchone()
    bank_balance = last["balance"] if last else None
    counts = c.execute(
        "select count(*) filter(where status='未匹配') as unmatched,"
        " count(*) filter(where status='已匹配') as matched,"
        " count(*) as total,"
        " coalesce(sum(inflow) filter(where status='未匹配'),0) as unmatched_in,"
        " coalesce(sum(outflow) filter(where status='未匹配'),0) as unmatched_out"
        " from bank_tx where l=%s and p=%s",
        (l, p),
    ).fetchone()
    return dict(
        book_balance=book_balance,
        bank_balance=bank_balance,
        diff=(bank_balance - book_balance) if bank_balance is not None and book_balance is not None else None,
        **{k: counts[k] for k in ("unmatched", "matched", "total", "unmatched_in", "unmatched_out")},
    )


def apply_scope(d, scope, doc=None):
    if scope is None:
        return d
    out = dict(d)
    out["stores"] = [x for x in (out.get("stores") or []) if x.get("id") in scope]
    out["vouchers"] = [x for x in (out.get("vouchers") or []) if x.get("s") in scope]
    for key in ("items", "invoices", "assets", "payroll", "members", "member_txs", "diff_tickets"):
        rows = out.get(key) or []
        if rows and isinstance(rows[0], dict) and "s" in rows[0]:
            out[key] = [x for x in rows if x.get("s") in scope]
    inc = sum((D(str(x.get("income") or 0)) for x in out["stores"]), D("0"))
    cost = sum((D(str(x.get("cost") or 0)) for x in out["stores"]), D("0"))
    if isinstance(out.get("summary"), dict):
        out["summary"] = dict(out["summary"], income=inc, cost=cost, profit=inc - cost, scope="指定门店")
    out["scope_mode"] = "custom"
    out["scope_stores"] = sorted(scope)
    return out


def read_state(c, l, p, u, period, scope=None):
    doc = compute(c, l, p)
    ps = c.execute("select * from period where l=%s order by p desc", (l,)).fetchall()
    trend = c.execute(
        """select v.dt,coalesce(sum(-e.amt) filter(where a.kind='收入'),0) income,coalesce(sum(e.amt) filter(where a.kind='支出'),0) cost, sum(e.amt) filter(where a.id in ('1001','1002')) flow from voucher v join entry e on v.id=e.v join account a on e.code=a.id and a.l=e.l where v.l=%s and v.status='已过账' and v.p<=%s group by v.dt order by v.dt""",
        (l, p),
    ).fetchall()
    opening_rows = c.execute(
        "select o.*,a.title from opening o join account a on a.id=o.code and a.l=o.l where o.l=%s and o.p=%s order by o.code",
        (l, p),
    ).fetchall()
    common = dict(
        reserved=reserved(c, l, p),
        opening_rows=opening_rows,
        period=period,
        periods=ps,
        ledger=l,
        books=c.execute("select * from ledger order by id").fetchall(),
        trend=trend,
        role=u,
        demo=not protected,
        frozen=frozen(period),
        deadline=cutoff(p),
        invoice_summary=invoice_stats(c, l, p),
    )
    if u == "管理层":
        return dict(
            **common,
            summary=doc["summary"],
            accounts=doc["accounts"],
            stores=[],
            shares=[],
            vouchers=[],
            items=[],
            invoices=[],
            assets=[],
            payroll=[],
        )
    vs = c.execute(
        """select v.*,e.total,e.codes,f.filename,f.digest,r.id reversed from voucher v join
 (select v.id,sum(amt) filter(where amt>0) total,array_agg(code) codes from entry join voucher v on v.id=entry.v where v.l=%s and v.p=%s group by v.id)e on e.id=v.id left join filedata f on f.v=v.id left join voucher r on r.rev=v.id where v.l=%s and v.p=%s order by v.n desc""",
        (l, p, l, p),
    ).fetchall()
    return apply_scope(dict(
        **common,
        **doc,
        vouchers=vs,
        items=c.execute(
            "select i.*,v.id linked from inbox i left join voucher v on v.l=i.l and v.approval=i.num where i.l=%s and i.p=%s order by num",
            (l, p),
        ).fetchall(),
        receipts=c.execute(
            "select * from receipt where l=%s and p=%s", (l, p)
        ).fetchall(),
        batch=c.execute(
            "select at_time,actor,digest from batch where l=%s and p=%s", (l, p)
        ).fetchone(),
        events=c.execute(
            "select detail,actor,ts from audit where l=%s and action='月结节点' and detail like %s order by id",
            (l, p + " %"),
        ).fetchall(),
        invoices=c.execute(
            "select * from invoice where l=%s and p=%s order by dt desc,id desc",
            (l, p),
        ).fetchall(),
        assets=asset_rows(c, l, p),
        payroll=c.execute(
            "select * from payroll where l=%s and p=%s order by s,employee",
            (l, p),
        ).fetchall(),
        nodes=node_rows(c, l, p, period),
        recon_latest=c.execute(
            "select * from recon_run where l=%s and p=%s order by id desc limit 1", (l, p)
        ).fetchone(),
        recalc=recalc_rows(c, l, p),
        diff_tickets=c.execute(
            "select * from diff_ticket where l=%s and p=%s order by id desc", (l, p)
        ).fetchall(),
        artifacts=c.execute(
            "select * from artifact where l=%s and p=%s order by id desc limit 100", (l, p)
        ).fetchall(),
        imports=c.execute(
            "select * from import_batch where l=%s and p=%s order by id desc limit 50", (l, p)
        ).fetchall(),
        metrics=c.execute(
            "select * from metric_registry where l=%s and active=true order by code", (l,)
        ).fetchall(),
        store_sources=c.execute(
            "select * from store_source where l=%s order by id desc limit 20", (l,)
        ).fetchall(),
        store_changes=c.execute(
            "select * from store_change where l=%s order by id desc limit 50", (l,)
        ).fetchall(),
        members=[
            dict(card, refund=member_refund_info(c, l, card))
            for card in c.execute("select * from member_card where l=%s order by id", (l,)).fetchall()
        ],
        member_txs=c.execute(
            "select * from member_tx where l=%s order by id desc limit 200", (l,)
        ).fetchall(),
        partner_roster=c.execute(
            "select * from partner_roster where l=%s order by name", (l,)
        ).fetchall(),
        employees=c.execute(
            "select * from employee where l=%s order by code", (l,)
        ).fetchall(),
        grades=c.execute(
            "select * from payroll_grade where l=%s order by level", (l,)
        ).fetchall(),
        budget_info=budget_info(c, l, p, period),
        invoice_recon=invoice_reconcile(c, l, p),
        bank=bank_summary(c, l, p, doc),
        bank_txs=c.execute(
            "select * from bank_tx where l=%s and p=%s order by dt desc,id desc", (l, p)
        ).fetchall(),
        integration=c.execute(
            "select count(*) filter(where source='日结') as pos,"
            " count(*) filter(where source='审批') as approval"
            " from voucher where l=%s and p=%s and status<>'已作废'",
            (l, p),
        ).fetchone(),
    ), scope)


def run(c, u, op, b, account=None, sid=None):
    l = int(b.get("l", 1))
    p = b.get("p", "")

    def allow(*rs):
        require(u in rs, "当前岗位没有此操作权限", 403)

    def admin():
        require(is_admin(account), "仅管理员可访问系统设置", 403)

    if op == "settings":
        admin()
        users = load_users() or {}
        accounts_out = []
        for name, x in users.items():
            accounts_out.append(
                dict(
                    username=name,
                    name=x.get("name") or name,
                    role=x.get("role"),
                    active=x.get("active", True) is not False,
                    is_admin=bool(x.get("is_admin")),
                    last_login=x.get("last_login"),
                    created_at=x.get("created_at"),
                    password_changed_at=x.get("password_changed_at") or x.get("created_at"),
                    password_expired=password_expired(x),
                    data_scope=x.get("data_scope") or "all",
                    stores=x.get("stores") or [],
                )
            )
        accounts_out.sort(key=lambda x: (not x["is_admin"], x["username"]))
        book_rows = c.execute("select id,title from ledger order by id").fetchall()
        backup_rows = []
        bdir = DATA / "backups"
        if bdir.is_dir():
            for f in sorted(
                bdir.glob("*.dump"), key=lambda x: x.stat().st_mtime, reverse=True
            )[:10]:
                st = f.stat()
                backup_rows.append(
                    dict(
                        name=f.name,
                        size=st.st_size,
                        mtime=datetime.fromtimestamp(st.st_mtime).strftime(
                            "%Y-%m-%d %H:%M:%S"
                        ),
                    )
                )
        return dict(
            settings=get_settings(),
            accounts=accounts_out,
            roles=roles,
            books=book_rows,
            backups=backup_rows,
            current=account,
            current_sid=sid,
            version="V2.3.0",
        )
    if op == "settings_save":
        admin()
        s = get_settings()
        if "org_name" in b:
            name = str(b.get("org_name") or "").strip()
            require(2 <= len(name) <= 40, "机构名称请控制在 2–40 字")
            s["org_name"] = name
        if "default_book" in b:
            try:
                db_id = int(b.get("default_book") or 0)
            except (TypeError, ValueError):
                require(False, "默认账套无效")
            if db_id:
                require(
                    c.execute("select 1 from ledger where id=%s", (db_id,)).fetchone(),
                    "默认账套不存在",
                )
            s["default_book"] = db_id
        limits = (
            ("session_timeout", 5, 240, "会话超时"),
            ("login_max_fail", 3, 10, "登录失败次数"),
            ("lock_minutes", 1, 60, "锁定时长"),
            ("password_min_length", 8, 32, "密码最小长度"),
            ("password_expire_days", 0, 3650, "密码有效期"),
            ("password_history", 0, 10, "密码历史保留数量"),
            ("backup_hour", 0, 23, "自动备份小时"),
        )
        for key, lo, hi, label in limits:
            if key in b:
                try:
                    val = int(b.get(key))
                except (TypeError, ValueError):
                    require(False, f"{label}无效")
                require(lo <= val <= hi, f"{label}需在 {lo}–{hi} 之间")
                s[key] = val
        if "password_need_letter_digit" in b:
            s["password_need_letter_digit"] = bool(b.get("password_need_letter_digit"))
        if "auto_backup" in b:
            s["auto_backup"] = bool(b.get("auto_backup"))
        if "offsite_dir" in b:
            off = str(b.get("offsite_dir") or "").strip()
            require(len(off) <= 300, "异地备份目录过长")
            if off:
                require(off.startswith("/") or off.startswith("~"), "异地备份目录需为绝对路径")
                try:
                    Path(off).expanduser().mkdir(mode=0o700, parents=True, exist_ok=True)
                except OSError:
                    require(False, "异地备份目录不可写", 400)
            s["offsite_dir"] = off
        save_settings(s)
        log(c, l, u, "修改系统设置", "保存系统参数与安全策略")
        return dict(settings=s)
    if op == "account_add":
        admin()
        data = json.loads(authfile.read_text()) if authfile.is_file() else {"users": {}}
        users = data.get("users") or {}
        username = str(b.get("username") or "").strip()
        require(
            bool(re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{2,31}", username)),
            "账号需以字母开头，3–32 位字母、数字或 _ . -",
        )
        require(username not in users, "账号已存在")
        name = str(b.get("name") or "").strip()
        require(1 <= len(name) <= 30, "请填写姓名或备注（30 字以内）")
        role = b.get("role")
        require(role in roles, "岗位无效")
        pw = str(b.get("password") or "")
        problem = password_problem(pw)
        require(not problem, problem)
        scope = str(b.get("data_scope") or "all")
        require(scope in ("all", "custom"), "数据范围无效")
        stores_raw = b.get("stores") or []
        if isinstance(stores_raw, str):
            stores_raw = re.split(r"[,，\s]+", stores_raw)
        stores = sorted({str(x).strip() for x in stores_raw if str(x).strip()})
        if scope == "custom":
            require(stores, "指定门店范围时请填写至少一个门店编码")
        users[username] = {
            "role": role,
            "name": name,
            "hash": PasswordHasher().hash(pw),
            "active": True,
            "is_admin": bool(b.get("is_admin")),
            "data_scope": scope,
            "stores": stores if scope == "custom" else [],
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "password_history": [],
            "password_changed_at": datetime.now().isoformat(timespec="seconds"),
        }
        data["users"] = users
        write_accounts(data)
        log(c, l, u, "新增账号", f"{username} · {role} · {name}")
        return dict(username=username)
    if op == "account_update":
        admin()
        data = json.loads(authfile.read_text()) if authfile.is_file() else {"users": {}}
        users = data.get("users") or {}
        username = str(b.get("username") or "").strip()
        require(username in users, "账号不存在")
        target = users[username]
        if "name" in b:
            name = str(b.get("name") or "").strip()
            require(1 <= len(name) <= 30, "请填写姓名或备注（30 字以内）")
            target["name"] = name
        if "role" in b:
            require(b.get("role") in roles, "岗位无效")
            if username == account:
                require(b.get("role") == target.get("role"), "不能修改当前登录账号的岗位")
            target["role"] = b.get("role")
        if "active" in b:
            active = bool(b.get("active"))
            if username == account:
                require(active, "不能停用当前登录账号")
            target["active"] = active
        if "is_admin" in b:
            is_adm = bool(b.get("is_admin"))
            if username == account:
                require(is_adm, "不能取消当前账号的管理员身份")
            target["is_admin"] = is_adm
        if "data_scope" in b:
            scope = str(b.get("data_scope") or "all")
            require(scope in ("all", "custom"), "数据范围无效")
            target["data_scope"] = scope
            if scope == "all":
                target["stores"] = []
        elif "stores" in b:
            stores_raw = b.get("stores") or []
            if isinstance(stores_raw, str):
                stores_raw = re.split(r"[,，\s]+", stores_raw)
            target["stores"] = sorted({str(x).strip() for x in stores_raw if str(x).strip()})
        if "stores" in b and "data_scope" in b and str(b.get("data_scope")) == "custom":
            stores_raw = b.get("stores") or []
            if isinstance(stores_raw, str):
                stores_raw = re.split(r"[,，\s]+", stores_raw)
            target["stores"] = sorted({str(x).strip() for x in stores_raw if str(x).strip()})
            require(target["stores"], "指定门店范围时请填写至少一个门店编码")
        if target.get("data_scope") == "custom" and not target.get("stores"):
            require(False, "指定门店范围时请填写至少一个门店编码")
        active_admins = [
            n
            for n, x in users.items()
            if x.get("is_admin") and x.get("active", True) is not False
        ]
        require(active_admins, "至少保留一个启用的管理员账号")
        data["users"] = users
        write_accounts(data)
        log(c, l, u, "修改账号", f"{username} · {target.get('role')} · {target.get('name')}")
        return {}
    if op == "account_reset":
        admin()
        data = json.loads(authfile.read_text()) if authfile.is_file() else {"users": {}}
        users = data.get("users") or {}
        username = str(b.get("username") or "").strip()
        require(username in users, "账号不存在")
        pw = str(b.get("password") or "")
        problem = password_problem(pw)
        require(not problem, problem)
        require(not password_reused(username, pw, users), "新密码不能与当前或历史密码相同")
        old_hash = users[username].get("hash")
        users[username]["hash"] = PasswordHasher().hash(pw)
        remember_password(username, users[username], old_hash)
        data["users"] = users
        write_accounts(data)
        log(c, l, u, "重置密码", username)
        return {}
    if op == "account_password":
        require(account, "当前账号不支持修改密码", 400)
        data = json.loads(authfile.read_text()) if authfile.is_file() else {"users": {}}
        users = data.get("users") or {}
        require(account in users, "账号不存在")
        old = str(b.get("old_password") or "")
        try:
            PasswordHasher().verify(users[account]["hash"], old)
        except VerifyMismatchError:
            require(False, "原密码不正确", 403)
        pw = str(b.get("new_password") or "")
        problem = password_problem(pw)
        require(not problem, problem)
        require(not password_reused(account, pw, users), "新密码不能与当前或历史密码相同")
        old_hash = users[account].get("hash")
        users[account]["hash"] = PasswordHasher().hash(pw)
        remember_password(account, users[account], old_hash)
        data["users"] = users
        write_accounts(data)
        log(c, l, u, "修改密码", account)
        return {}
    if op == "backup":
        admin()
        try:
            name, size = dump_database("astraea")
        except Exception:
            require(False, "备份失败，请检查磁盘空间与数据库状态", 500)
        log(c, l, u, "数据备份", name)
        return dict(name=name, size=size)
    if op == "restore_drill":
        admin()
        bdir = DATA / "backups"
        files = sorted(bdir.glob("*.dump"), key=lambda x: x.stat().st_mtime, reverse=True) if bdir.is_dir() else []
        require(files, "还没有可用的备份文件", 400)
        src = files[0]
        dbname = "astraea_drill_" + datetime.now().strftime("%Y%m%d_%H%M%S")
        pg_restore = shutil.which("pg_restore") or "/opt/homebrew/opt/postgresql@16/bin/pg_restore"
        createdb = shutil.which("createdb") or "/opt/homebrew/opt/postgresql@16/bin/createdb"
        dropdb = shutil.which("dropdb") or "/opt/homebrew/opt/postgresql@16/bin/dropdb"
        psql = shutil.which("psql") or "/opt/homebrew/opt/postgresql@16/bin/psql"
        common = ["-h", str(DATA / "db"), "-p", "55487", "-U", "astraea"]
        made = False
        try:
            subprocess.run([createdb, *common, "--maintenance-db=postgres", dbname], check=True, capture_output=True, timeout=60)
            made = True
            subprocess.run([pg_restore, *common, "-d", dbname, "--no-owner", "--no-privileges", str(src)], check=True, capture_output=True, timeout=180)
            count = subprocess.run([psql, *common, "-d", dbname, "-tAc", "select count(*) from voucher"], check=True, capture_output=True, text=True, timeout=30).stdout.strip()
            require(count.isdigit(), "恢复后校验失败")
        except subprocess.CalledProcessError as exc:
            require(False, "恢复演练失败：" + ((exc.stderr or b"")[:120].decode(errors="ignore") if isinstance(exc.stderr, bytes) else str(exc.stderr)[:120]), 500)
        finally:
            if made:
                try:
                    subprocess.run([dropdb, *common, "--maintenance-db=postgres", dbname], check=False, capture_output=True, timeout=60)
                except Exception:
                    pass
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        s = get_settings()
        s["last_restore_drill"] = f"{stamp} · {src.name} · voucher={count}"
        save_settings(s)
        log(c, l, u, "恢复演练", s["last_restore_drill"])
        return dict(backup=src.name, vouchers=int(count), at=stamp)
    if op == "session_list":
        admin()
        timeout_min = get_settings()["session_timeout"]
        rows = c.execute(
            "select sid,actor,account,ip,ua,created,touched,(sid=%s) as current "
            "from sessions where touched>now()-(%s * interval '1 minute') "
            "order by touched desc limit 100",
            (sid, timeout_min),
        ).fetchall()
        return dict(rows=rows, current_sid=sid, timeout=timeout_min)
    if op == "session_revoke":
        admin()
        target = str(b.get("sid") or "").strip()
        require(target, "缺少会话标识")
        require(target != sid, "不能在当前会话中强制下线自己")
        hit = c.execute("delete from sessions where sid=%s returning actor,account", (target,)).fetchone()
        require(hit, "会话不存在或已过期")
        log(c, l, u, "强制下线", f"{hit.get('account') or hit.get('actor')} · {target}")
        return {}
    if op == "audit_search":
        admin()
        q = str(b.get("q") or "").strip()
        try:
            limit = max(1, min(int(b.get("limit") or 100), 5000))
            offset = max(0, int(b.get("offset") or 0))
        except (TypeError, ValueError):
            require(False, "分页参数无效")
        where = "l=%s"
        params = [l]
        if q:
            esc = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            like = "%" + esc + "%"
            where += (
                " and (coalesce(actor,'') ilike %s or coalesce(action,'') ilike %s"
                " or coalesce(detail,'') ilike %s or coalesce(ts,'') ilike %s)"
            )
            params += [like, like, like, like]
        total = c.execute(f"select count(*) as n from audit where {where}", tuple(params)).fetchone()["n"]
        rows = c.execute(
            f"select id,ts,actor,action,detail,digest from audit where {where} order by id desc limit %s offset %s",
            tuple(params + [limit, offset]),
        ).fetchall()
        return dict(rows=rows, total=total, limit=limit, offset=offset, head=verify(c, l), q=q)
    if op == "health":
        admin()
        now = datetime.now()
        db_bytes = c.execute("select pg_database_size(current_database()) as n").fetchone()["n"]
        disk = shutil.disk_usage(DATA)
        bdir = DATA / "backups"
        dumps = sorted(
            [x for x in bdir.glob("*.dump") if x.is_file()],
            key=lambda x: x.stat().st_mtime,
            reverse=True,
        ) if bdir.is_dir() else []
        latest = None
        if dumps:
            st = dumps[0].stat()
            latest = dict(
                name=dumps[0].name,
                size=st.st_size,
                age_hours=round((time.time() - st.st_mtime) / 3600, 2),
            )
        restore_probe = None
        if dumps:
            pg_restore = shutil.which("pg_restore") or "/opt/homebrew/opt/postgresql@16/bin/pg_restore"
            try:
                probe = subprocess.run(
                    [pg_restore, "-l", str(dumps[0])],
                    capture_output=True,
                    timeout=30,
                )
                restore_probe = probe.returncode == 0
            except Exception:
                restore_probe = False
        period_row = c.execute(
            "select p,step,closed,reopen from period where l=%s order by p desc limit 1", (l,)
        ).fetchone()
        overdue = []
        if period_row and not period_row.get("closed"):
            for i in range(int(period_row.get("step") or 0), 15):
                due = NODE_DUE[i]
                if due < now.day:
                    overdue.append(f"{i + 1}.{NODE_NAMES[i]}（应 {due} 日前）")
        sessions_now = c.execute(
            "select count(*) as n from sessions where touched>now()-(%s * interval '1 minute')",
            (get_settings()["session_timeout"],),
        ).fetchone()["n"]
        warnings = []
        s = get_settings()
        off = str(s.get("offsite_dir") or "").strip()
        offsite_ready = bool(off and Path(off).expanduser().is_dir())
        if not off:
            warnings.append("未设置异地备份目录")
        elif not offsite_ready:
            warnings.append("异地备份目录不可访问")
        if not s.get("last_restore_drill"):
            warnings.append("尚未执行恢复演练")
        if not latest:
            warnings.append("尚无备份文件")
        elif latest["age_hours"] > 36:
            warnings.append(f"最近备份已 {latest['age_hours']} 小时未更新")
        if latest and restore_probe is False:
            warnings.append("最近备份 pg_restore 读取校验失败")
        if disk.free < 2 * 1024 ** 3:
            warnings.append(f"磁盘剩余 {round(disk.free / 1024 ** 3, 1)} GB，低于 2 GB")
        if overdue:
            warnings.append(f"月结有 {len(overdue)} 个节点逾期")
        return dict(
            db_bytes=db_bytes,
            db_size=f"{round(db_bytes / 1024 / 1024, 1)} MB",
            disk_free_gb=round(disk.free / 1024 ** 3, 1),
            latest_backup=latest,
            backup_count=len(dumps),
            restore_probe=restore_probe,
            offsite_dir=off,
            offsite_ready=offsite_ready,
            last_restore_drill=s.get("last_restore_drill"),
            period=period_row,
            overdue=overdue,
            sessions=sessions_now,
            warnings=warnings,
            ok=not warnings,
        )

    require(
        c.execute("select 1 from ledger where id=%s", (l,)).fetchone(), "账套不存在"
    )
    if op == "book":
        require(u == "审核" or is_admin(account), "当前岗位没有此操作权限", 403)
        title = b["title"].strip()
        require(0 < len(title) <= 36, "请填写账套名")
        l = create_book(c, title)
        log(c, l, u, "建账", title)
        return dict(l=l)
    if op == "period":
        require(u == "审核" or is_admin(account), "当前岗位没有此操作权限", 403)
        c.execute("select id from ledger where id=%s for update", (l,))
        require(re.fullmatch(r"20\d\d-(0[1-9]|1[012])", p), "期间无效")
        require(
            not c.execute(
                "select 1 from period where l=%s and p>%s and step>=6", (l, p)
            ).fetchone(),
            "不可向已定稿历史插入期间",
        )
        c.execute("insert into period(l,p) values(%s,%s)", (l, p))
        log(c, l, u, "新建期间", p)
        return {}
    if op == "carry_profit":
        require(u == "审核" or is_admin(account), "当前岗位没有此操作权限", 403)
        prow = c.execute(
            "select * from period where l=%s and p=%s for update", (l, p)
        ).fetchone()
        require(prow, "期间不存在")
        require(not prow["closed"], "期间已关账，不能结转")
        require(
            not c.execute(
                "select 1 from voucher where l=%s and p=%s and source='结转'",
                (l, p),
            ).fetchone(),
            "本期已生成结转损益凭证",
        )
        rows = c.execute(
            """select v.s,a.kind,e.code,sum(e.amt) amt
 from voucher v join entry e on e.v=v.id join account a on a.id=e.code and a.l=e.l
 where v.l=%s and v.p=%s and v.status='已过账' and v.source<>'结转'
 and a.kind in ('收入','支出') group by v.s,a.kind,e.code order by v.s,e.code""",
            (l, p),
        ).fetchall()
        groups = {}
        for x in rows:
            groups.setdefault(x["s"], []).append(x)
        y, m = (int(z) for z in p.split("-"))
        dt = date(y, m, calendar.monthrange(y, m)[1])
        created = []
        for s, items in groups.items():
            vlines = []
            profit = D("0")
            for x in items:
                bal = D(str(x["amt"]))
                if bal == 0:
                    continue
                vlines.append({"code": x["code"], "amt": -bal})
                profit += bal
            if profit != 0:
                vlines.append({"code": "4103", "amt": profit})
            if not vlines:
                continue
            out = write(
                c,
                l,
                p,
                u,
                {
                    "s": s,
                    "memo": "期末结转损益",
                    "dt": str(dt),
                    "source": "结转",
                    "lines": vlines,
                },
            )
            created.append(out["id"])
        require(created, "本期没有需要结转的损益")
        log(c, l, u, "期末结转", f"{p} 生成 {len(created)} 张结转凭证（待审核）")
        return dict(created=len(created), ids=created)

    if op == "opening_import":
        require(u == "审核" or is_admin(account), "当前岗位没有此操作权限", 403)
        prow = c.execute("select * from period where l=%s and p=%s for update", (l, p)).fetchone()
        require(prow, "期间不存在")
        require(not prow["closed"], "期间已关账，不能修改期初")
        text = str(b.get("text") or "").strip()
        require(text and len(text) <= 100000, "请粘贴期初余额（科目代码,金额；借正贷负）")
        rows_in = []
        for line_no, line in enumerate(text.splitlines(), 1):
            if not line.strip():
                continue
            cells = [x.strip() for x in next(csv.reader([line]))]
            if len(cells) < 2:
                cells = [x.strip() for x in re.split(r"[,\t，\s]+", line) if x.strip()]
            if len(cells) < 2:
                require(False, f"第 {line_no} 行格式应为 科目代码,金额")
            if line_no == 1 and ("科目" in cells[0] or cells[0].lower() in ("code", "account")):
                continue
            code = cells[0]
            require(c.execute("select 1 from account where l=%s and id=%s", (l, code)).fetchone(), f"第 {line_no} 行科目不存在：{code}")
            try:
                amt = money(cells[1].replace(",", ""))
            except Exception:
                require(False, f"第 {line_no} 行金额无效")
            require(amt != 0, f"第 {line_no} 行金额不能为 0")
            rows_in.append((code, amt))
        require(len(rows_in) >= 2 and sum(x[1] for x in rows_in) == 0, "期初借贷合计必须为 0，至少两行")
        c.execute("delete from opening where l=%s and p=%s", (l, p))
        for code, amt in rows_in:
            c.execute("insert into opening(l,p,code,amt) values(%s,%s,%s,%s)", (l, p, code, amt))
        log(c, l, u, "录入期初", f"{p} {len(rows_in)} 行 · 合计 0")
        return dict(count=len(rows_in))

    if op == "year_close":
        require(u == "审核" or is_admin(account), "当前岗位没有此操作权限", 403)
        require(re.fullmatch(r"20\d\d-12", p), "年结只能在 12 月期间执行")
        prow = c.execute("select * from period where l=%s and p=%s for update", (l, p)).fetchone()
        require(prow, "期间不存在")
        require(not prow["closed"], "期间已关账，不能年结")
        y, _ = p.split("-")
        rows = c.execute(
            "select v.s,sum(e.amt) bal from voucher v join entry e on e.v=v.id "
            "where v.l=%s and left(v.p,4)=%s and v.status='已过账' and e.code='4103' "
            "group by v.s having round(sum(e.amt),2)<>0 order by v.s",
            (l, y),
        ).fetchall()
        require(rows, "本年利润无余额，无需年结")
        created = []
        for r in rows:
            bal = r["bal"]
            out = write(
                c, l, p, u,
                {"s": r["s"], "memo": "年末结转本年利润", "dt": f"{y}-12-31",
                 "source": "结转", "lines": [{"code": "4103", "amt": -bal}, {"code": "4104", "amt": bal}]},
            )
            created.append(out["id"])
        log(c, l, u, "年结", f"{p} 结转 {len(created)} 张 4103→4104 凭证（待审核）")
        return dict(created=len(created), ids=created)

    if op == "bank_import":
        require(u in ("制单", "审核") or is_admin(account), "当前岗位没有此操作权限", 403)
        text = str(b.get("csv") or b.get("text") or "").strip()
        require(text and len(text) <= 200000, "请粘贴银行流水 CSV（日期,摘要,收入,支出,余额,流水号）")
        batch = datetime.now().strftime("%Y%m%d%H%M%S")
        parsed = []
        for i, cells in enumerate(csv.reader(io.StringIO(text))):
            if not cells or not any(str(x).strip() for x in cells):
                continue
            cells = [str(x).strip() for x in cells]
            if i == 0 and any("日期" in x or "date" in x.lower() for x in cells[:2]):
                continue
            require(len(cells) >= 5, f"第 {i + 1} 行至少 5 列：日期,摘要,收入,支出,余额")
            try:
                dt = date.fromisoformat(cells[0].replace("/", "-"))
            except ValueError:
                require(False, f"第 {i + 1} 行日期无效")
            require(str(dt)[:7] == p, f"第 {i + 1} 行日期不在当前期间 {p}")
            summary = (cells[1] or "银行流水")[:200]
            try:
                inflow = money((cells[2] or "0").replace(",", ""))
                outflow = money((cells[3] or "0").replace(",", ""))
                bal = money(cells[4].replace(",", "")) if cells[4] else None
            except Exception:
                require(False, f"第 {i + 1} 行金额无效")
            require(inflow >= 0 and outflow >= 0 and (inflow or outflow), f"第 {i + 1} 行收支金额无效")
            ref = cells[5][:80] if len(cells) > 5 else ""
            dg = digest([l, str(dt), summary, str(inflow), str(outflow), str(bal), ref])
            parsed.append((l, p, dt, summary, inflow, outflow, bal, ref, batch, dg))
        require(parsed, "没有可导入的银行流水")
        inserted = 0
        for row in parsed:
            r = c.execute(
                "insert into bank_tx(l,p,dt,summary,inflow,outflow,balance,ref,batch,digest)"
                " values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) on conflict(l,digest) do nothing returning id",
                row,
            ).fetchone()
            inserted += 1 if r else 0
        log(c, l, u, "银行流水导入", f"{p} 新增 {inserted} 条，跳过重复 {len(parsed)-inserted} 条")
        return dict(inserted=inserted, skipped=len(parsed) - inserted, total=len(parsed))

    if op == "bank_auto_match":
        require(u in ("制单", "审核") or is_admin(account), "当前岗位没有此操作权限", 403)
        txs = c.execute(
            "select * from bank_tx where l=%s and p=%s and status='未匹配' order by dt,id", (l, p)
        ).fetchall()
        matched = 0
        for t in txs:
            amt = t["inflow"] if t["inflow"] else -t["outflow"]
            v = c.execute(
                "select v.id,v.dt from voucher v join entry e on e.v=v.id "
                "where v.l=%s and v.p=%s and v.status='已过账' and e.code='1002' and e.amt=%s "
                "and not exists (select 1 from bank_tx b where b.matched_v=v.id) "
                "and abs(v.dt-%s)<=7 order by abs(v.dt-%s),v.id limit 1",
                (l, p, amt, t["dt"], t["dt"]),
            ).fetchone()
            if v:
                c.execute(
                    "update bank_tx set matched_v=%s,matched_at=now(),status='已匹配' where id=%s",
                    (v["id"], t["id"]),
                )
                matched += 1
        log(c, l, u, "银行自动匹配", f"{p} 匹配 {matched}/{len(txs)} 条")
        return dict(matched=matched, total=len(txs), unmatched=len(txs) - matched)

    if op == "approval_import":
        require(u in ("制单", "审核") or is_admin(account), "当前岗位没有此操作权限", 403)
        text = str(b.get("text") or b.get("csv") or "").strip()
        require(text and len(text) <= 200000, "请粘贴企微审批导出 CSV（审批单号,日期,门店,摘要,金额[,借方科目,贷方科目]）")
        inserted = skipped = 0
        total = D("0")
        for i, cells in enumerate(csv.reader(io.StringIO(text))):
            if not cells or not any(str(x).strip() for x in cells):
                continue
            cells = [str(x).strip() for x in cells]
            if i == 0 and ("审批" in cells[0] or "单号" in cells[0] or "approval" in cells[0].lower()):
                continue
            require(len(cells) >= 5, f"第 {i + 1} 行至少 5 列：审批单号,日期,门店,摘要,金额")
            ap, dt_raw, s, memo, amt_raw = cells[:5]
            require(ap, f"第 {i + 1} 行审批单号为空")
            try:
                dt = date.fromisoformat(dt_raw.replace("/", "-"))
            except ValueError:
                require(False, f"第 {i + 1} 行日期无效")
            require(str(dt)[:7] == p, f"第 {i + 1} 行日期不在当前期间 {p}")
            require(c.execute("select 1 from store where l=%s and id=%s", (l, s)).fetchone(), f"第 {i + 1} 行门店不存在：{s}")
            try:
                amt = money(amt_raw.replace(",", ""))
            except Exception:
                require(False, f"第 {i + 1} 行金额无效")
            require(amt > 0, f"第 {i + 1} 行金额须大于零")
            dr = cells[5] if len(cells) > 5 and cells[5] else "6602"
            cr = cells[6] if len(cells) > 6 and cells[6] else "1002"
            for code in (dr, cr):
                require(c.execute("select 1 from account where l=%s and id=%s", (l, code)).fetchone(), f"第 {i + 1} 行科目不存在：{code}")
            if c.execute("select 1 from voucher where l=%s and approval=%s", (l, ap)).fetchone():
                skipped += 1
                continue
            write(c, l, p, u, dict(dt=str(dt), s=s, memo=memo[:180] or "企微审批", source="审批", approval=ap, lines=[dict(code=dr, amt=amt), dict(code=cr, amt=-amt)]))
            inserted += 1
            total += amt
        require(inserted or skipped, "没有可导入的审批单")
        log(c, l, u, "企微审批导入", f"{p} 新增 {inserted} 张，跳过 {skipped} 张")
        return dict(inserted=inserted, skipped=skipped, total=str(total))

    if op == "pos_daily_import":
        require(u in ("制单", "审核") or is_admin(account), "当前岗位没有此操作权限", 403)
        text = str(b.get("text") or b.get("csv") or "").strip()
        require(text and len(text) <= 200000, "请粘贴 POS 日结 CSV（日期,门店,销售额,成本）")
        inserted = skipped = 0
        for i, cells in enumerate(csv.reader(io.StringIO(text))):
            if not cells or not any(str(x).strip() for x in cells):
                continue
            cells = [str(x).strip() for x in cells]
            if i == 0 and ("日期" in cells[0] or "date" in cells[0].lower()):
                continue
            require(len(cells) >= 4, f"第 {i + 1} 行至少 4 列：日期,门店,销售额,成本")
            dt_raw, s, income_raw, cost_raw = cells[:4]
            try:
                dt = date.fromisoformat(dt_raw.replace("/", "-"))
                income = money((income_raw or "0").replace(",", ""))
                cost = money((cost_raw or "0").replace(",", ""))
            except Exception:
                require(False, f"第 {i + 1} 行日期或金额无效")
            require(str(dt)[:7] == p, f"第 {i + 1} 行日期不在当前期间 {p}")
            require(c.execute("select 1 from store where l=%s and id=%s", (l, s)).fetchone(), f"第 {i + 1} 行门店不存在：{s}")
            require(income >= 0 and cost >= 0 and (income or cost), f"第 {i + 1} 行销售额与成本不能同时为零")
            ap = f"POS-{s}-{dt}"
            if c.execute("select 1 from voucher where l=%s and approval=%s", (l, ap)).fetchone():
                skipped += 1
                continue
            vlines = []
            if income:
                vlines += [dict(code="1002", amt=income), dict(code="6001", amt=-income)]
            if cost:
                vlines += [dict(code="6401", amt=cost), dict(code="1405", amt=-cost)]
            write(c, l, p, u, dict(dt=str(dt), s=s, memo=f"POS日结 {dt} {s}"[:180], source="日结", approval=ap, lines=vlines))
            inserted += 1
        require(inserted or skipped, "没有可导入的 POS 日结")
        log(c, l, u, "POS日结导入", f"{p} 新增 {inserted} 张，跳过 {skipped} 张")
        return dict(inserted=inserted, skipped=skipped)

    if op == "state" and not p:
        r = c.execute("select max(p) p from period where l=%s", (l,)).fetchone()
        if not r["p"]:
            return dict(
                empty=True,
                ledger=l,
                books=c.execute("select * from ledger order by id").fetchall(),
                role=u,
            )
        p = r["p"]
    if op in ("store", "next"):
        c.execute("select id from ledger where id=%s for update", (l,))
    pr = c.execute(
        "select * from period where l=%s and p=%s for update", (l, p)
    ).fetchone()
    require(pr, "期间不存在")
    if op == "state":
        out = read_state(c, l, p, u, pr, scope=account_scope(account))
        log(c, l, u, "查看工作台", p)
        return out
    allow("制单", "审核", "过账", "审计")
    if op == "audit":
        head = verify(c, l)
        return dict(
            head=head,
            rows=c.execute(
                "select * from audit where l=%s order by id desc limit 500", (l,)
            ).fetchall(),
        )
    if op in ("detail", "download"):
        v = int(b["id"])
        require(
            c.execute(
                "select 1 from voucher where l=%s and p=%s and id=%s", (l, p, v)
            ).fetchone(),
            "未找到凭证",
        )
        log(c, l, u, "查看凭证" if op == "detail" else "下载附件", v)
        if op == "detail":
            return lines(c, l, v)
        f = c.execute("select * from filedata where l=%s and v=%s", (l, v)).fetchone()
        require(f and digest(f["body"]) == f["digest"], "附件不存在或指纹异常")
        return Response(
            f["body"],
            media_type="application/octet-stream",
            headers={
                "Content-Disposition": "attachment; filename*=UTF-8''"
                + quote(f["filename"])
            },
        )
    allow("制单", "审核", "过账", "审计")
    if op == "node_sign":
        allow("审核", "审计")
        step = int(b.get("step", 6))
        role = str(b.get("signer_role", "")).strip()
        name = str(b.get("signer_name", "")).strip()
        require(step == 6 and role in ("门店", "督导") and 0 < len(name) <= 40, "请填写双签信息")
        c.execute(
            "insert into node_confirm(l,p,step,signer_role,signer_name,decision,note) values(%s,%s,%s,%s,%s,'确认',%s) on conflict do nothing",
            (l, p, step, role, name, str(b.get("note", "6号定稿双签"))[:200]),
        )
        log(c, l, u, "节点双签", f"{p} 定稿 {role} {name}")
        return dict(signs=c.execute("select * from node_confirm where l=%s and p=%s and step=6", (l, p)).fetchall())
    if op == "recon_run":
        allow("审核", "审计")
        return recon(c, l, p, u)
    if op == "recalc_submit":
        allow("审计")
        raw = base64.b64decode(b["file"], validate=True)
        require(0 < len(raw) <= 8000000, "复算文件为空或过大")
        res = reconcile(compute(c, l, p), raw)
        batch = c.execute("select digest,actor from batch where l=%s and p=%s", (l, p)).fetchone()
        metrics = c.execute("select code,rule,value from metric_registry where l=%s order by code", (l,)).fetchall()
        mv = digest([tuple(m.values()) for m in metrics])
        c.execute(
            "insert into recalc_batch(l,p,batch_digest,recacler,metrics_version,source_sha,diff,diff_digest,conclusion,file_sha) values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (l, p, batch["digest"] if batch else None, u, mv,
             Jsonb({"file": digest(raw), "batch": batch["digest"] if batch else None}),
             res["diff"], digest(res["errors"][:50]), "通过" if res["diff"] == 0 else "差异", digest(raw)),
        )
        log(c, l, u, "独立复算", f"{p} {digest(raw)} 差异 {res['diff']}")
        return dict(diff=res["diff"], errors=res["errors"][:50], count=res["count"])
    if op == "diff_add":
        allow("审核", "审计")
        s = str(b.get("s", "")).strip()
        cell = str(b.get("cell", "")).strip()[:80]
        ours = str(b.get("ours", "")).strip()[:80]
        theirs = str(b.get("theirs", "")).strip()[:80]
        require(s and cell and (ours or theirs), "请填写差异门店、单元格和差异值")
        require(c.execute("select 1 from store where l=%s and id=%s", (l, s)).fetchone(), "无效门店")
        c.execute(
            "insert into diff_ticket(l,p,s,cell,ours,theirs,delta,basis_voucher,attachment_sha,note,actor) values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (l, p, s, cell, ours, theirs, money(b.get("delta") or 0), str(b.get("basis_voucher", ""))[:80],
             str(b.get("attachment_sha", ""))[:128], str(b.get("note", ""))[:300], u),
        )
        log(c, l, u, "差异工单", f"{p} {s} {cell} {ours}/{theirs}")
        return {}
    if op == "diff_sign":
        allow("审核", "审计")
        tid = int(b["id"])
        row = c.execute("select * from diff_ticket where l=%s and p=%s and id=%s for update", (l, p, tid)).fetchone()
        require(row, "差异工单不存在")
        role = str(b.get("signer_role", "")).strip()
        name = str(b.get("signer_name", "")).strip()
        require(role in ("门店", "督导") and 0 < len(name) <= 40, "请填写签署岗位和姓名")
        col = "store_sign_name" if role == "门店" else "supervisor_sign_name"
        col_at = "store_sign_at" if role == "门店" else "supervisor_sign_at"
        c.execute(f"update diff_ticket set {col}=%s,{col_at}=now() where l=%s and id=%s", (name, l, tid))
        c.execute(
            "update diff_ticket set status=case when store_sign_name is not null and supervisor_sign_name is not null then '已双签' else '待签' end where l=%s and id=%s",
            (l, tid),
        )
        log(c, l, u, "差异双签", f"{p} {row['s']} {role} {name}")
        return {}
    if op == "diff_adjust":
        allow("审核")
        tid = int(b["id"])
        row = c.execute("select * from diff_ticket where l=%s and p=%s and id=%s for update", (l, p, tid)).fetchone()
        require(row, "差异工单不存在")
        c.execute("update diff_ticket set status='已调整',note=coalesce(note,'')||' | 调整：'||%s where l=%s and id=%s",
                  (str(b.get("note", ""))[:200], l, tid))
        log(c, l, u, "差异调整", f"{p} {row['s']}")
        return {}
    if op == "import_register":
        allow("制单", "审核")
        kind = str(b.get("kind", "")).strip()
        require(kind in ("日结", "月报", "四表", "合同", "审批", "会员"), "导入类型无效")
        raw = base64.b64decode(b["file"], validate=True) if b.get("file") else b""
        if b.get("file"):
            require(0 < len(raw) <= 8000000, "文件为空或过大")
            sha = digest(raw)
        else:
            sha = str(b.get("sha256", "")).strip().lower()
            require(re.fullmatch(r"[0-9a-f]{64}", sha), "缺少文件指纹")
        total_a = money(b.get("total_a") or 0)
        total_b = money(b.get("total_b") or 0)
        diff = rnd(total_a - total_b)
        rows = int(b.get("rows") or 0)
        status = "已校验" if abs(diff) <= D("0.005") else "差异"
        c.execute(
            "insert into import_batch(l,p,kind,file_name,sha256,mapping_version,total_rows,total_a,total_b,diff,source_type,status,actor) values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (l, p, kind, str(b.get("file_name", ""))[:160] or kind + "导入", sha,
             str(b.get("mapping_version", "v1"))[:40], rows, total_a, total_b, diff,
             str(b.get("source_type", "手工"))[:40], status, u),
        )
        log(c, l, u, "导入登记", f"{p} {kind} {sha[:12]} 差{diff} {status}")
        return dict(sha256=sha, diff=diff, status=status)
    if op == "member_card_add":
        allow("制单")
        s = str(b.get("s", "")).strip()
        card_no = str(b.get("card_no", "")).strip()
        require(s and 1 <= len(card_no) <= 30 and c.execute("select 1 from store where l=%s and id=%s", (l, s)).fetchone(), "请填写门店和卡号")
        principal = money(b.get("principal") or 0)
        gift = money(b.get("gift") or 0)
        deposit = money(b.get("deposit") or 0)
        require(principal >= 0 and gift >= 0 and deposit >= 0, "金额不能为负")
        c.execute(
            "insert into member_card(l,s,card_no,principal,gift,deposit,status,joined_at) values(%s,%s,%s,%s,%s,%s,'正常',%s)",
            (l, s, card_no, principal, gift, deposit, b.get("joined_at") or date.today()),
        )
        log(c, l, u, "开会员卡", f"{s} {card_no} 本金{principal} 赠{gift} 押金{deposit}")
        return {}
    if op == "member_tx_add":
        allow("制单")
        card = c.execute(
            "select * from member_card where l=%s and id=%s for update", (l, int(b["card"]))
        ).fetchone()
        require(card and card["status"] == "正常", "会员卡不存在或已退卡")
        kind = str(b.get("kind", "")).strip()
        dt = date.fromisoformat(str(b.get("dt") or date.today()))
        require(str(dt)[:7] == p, "交易日期必须在本期间")
        note = str(b.get("note", "")).strip()
        if kind == "消费":
            vals = [b.get(k) for k in ("list_price", "paid", "discount", "principal_used", "gift_used")]
            require(all(v is not None and str(v).strip() != "" for v in vals), "五项缺一不出结论：原价/实付/优惠/本金扣减/赠送扣减")
            lp, paid, disc, pu, gu = [money(v) for v in vals]
            require(lp > 0 and 0 <= disc <= lp and paid == lp - disc, "原价、实付、优惠不勾稽")
            require(pu >= 0 and gu >= 0 and paid == pu + gu, "实付应等于本金扣减+赠送扣减")
            bal = D(card["principal"]) + D(card["gift"])
            require(bal > 0 or (disc == 0 and pu == 0 and gu == 0 and paid == lp), "会员价仅限卡内有余额，余额为0按原价")
            require(pu <= D(card["principal"]) and gu <= D(card["gift"]), "扣减超过卡内余额")
            if gu > 0:
                require(pu == D(card["principal"]), "先扣本金后扣赠送")
            c.execute(
                "update member_card set principal=principal-%s,gift=gift-%s where l=%s and id=%s",
                (pu, gu, l, card["id"]),
            )
            c.execute(
                "insert into member_tx(l,card,p,dt,kind,list_price,paid,discount,principal_used,gift_used,note,actor) values(%s,%s,%s,%s,'消费',%s,%s,%s,%s,%s,%s,%s)",
                (l, card["id"], p, dt, lp, paid, disc, pu, gu, note, u),
            )
        elif kind == "充值":
            amt = money(b.get("recharge") or 0)
            pa = money(b.get("principal_add") or amt)
            ga = money(b.get("gift_add") or 0)
            eff = b.get("effective")
            require(amt > 0 and pa + ga == amt and isinstance(eff, bool), "充值金额与本金/赠送不勾稽，或缺少有效充值判定")
            require(note, "有效充值判定须人工指定并留痕")
            c.execute(
                "update member_card set principal=principal+%s,gift=gift+%s where l=%s and id=%s",
                (pa, ga, l, card["id"]),
            )
            c.execute(
                "insert into member_tx(l,card,p,dt,kind,paid,recharge,effective,note,actor) values(%s,%s,%s,%s,'充值',%s,%s,%s,%s,%s)",
                (l, card["id"], p, dt, amt, amt, eff, note, u),
            )
        else:
            require(False, "交易类型仅支持消费/充值")
        log(c, l, u, "会员流水", f"{card['card_no']} {kind} {note[:40]}")
        return {}
    if op == "member_refund":
        allow("制单", "审核")
        card = c.execute("select * from member_card where l=%s and id=%s for update", (l, int(b["card"]))).fetchone()
        require(card and card["status"] == "正常", "会员卡不存在或已退卡")
        require(str(b.get("note", "")).strip(), "退卡须填写人工确认说明")
        info = member_refund_info(c, l, card)
        c.execute(
            "insert into member_tx(l,card,p,dt,kind,list_price,paid,discount,principal_used,gift_used,note,actor) values(%s,%s,%s,%s,'退卡',%s,%s,%s,%s,%s,%s,%s)",
            (l, card["id"], p, date.today(), info["principal"], info["refundable"],
             info["discounts_after"], info["principal"], info["gift"], b["note"], u),
        )
        c.execute("update member_card set principal=0,gift=0,status='已退卡' where l=%s and id=%s", (l, card["id"]))
        log(c, l, u, "退卡", f"{card['card_no']} 应退{info['refundable']} 押金另退{info['deposit']}")
        return info
    if op == "employee_add":
        allow("审核")
        code = str(b.get("code", "")).strip()
        name = str(b.get("name", "")).strip()
        s = str(b.get("s", "")).strip()
        grade = int(b.get("grade", 0))
        require(re.fullmatch(r"[A-Za-z0-9_-]{2,20}", code) and 0 < len(name) <= 30, "请检查员工信息")
        require(c.execute("select 1 from store where l=%s and id=%s", (l, s)).fetchone(), "无效门店")
        require(c.execute("select 1 from payroll_grade where l=%s and level=%s", (l, grade)).fetchone(), "职级无效")
        c.execute(
            "insert into employee(l,code,name,s,grade,status,hired) values(%s,%s,%s,%s,%s,'在职',%s)",
            (l, code, name, s, grade, b.get("hired") or date.today()),
        )
        log(c, l, u, "新增员工", f"{code} {name} {s} 职级{grade}")
        return {}
    if op == "employee_leave":
        allow("审核")
        eid = int(b["id"])
        row = c.execute("select * from employee where l=%s and id=%s for update", (l, eid)).fetchone()
        require(row and row["status"] == "在职", "员工不存在或已离职")
        c.execute("update employee set status='离职',left_on=%s where l=%s and id=%s", (b.get("left_on") or date.today(), l, eid))
        log(c, l, u, "员工离职", f"{row['code']} {row['name']}（仅改状态，不删除档案）")
        return {}
    if op == "payroll_lock":
        allow("审核")
        require(not pr["payroll_locked"], "工资表已锁定")
        c.execute("update period set payroll_locked=true where l=%s and p=%s", (l, p))
        log(c, l, u, "锁定工资表", p)
        return {}
    if op == "payroll_export":
        allow("审核", "审计")
        rows = c.execute("select * from payroll where l=%s and p=%s order by s,employee", (l, p)).fetchall()
        tables = {
            "工资表": [["门店", "姓名", "职级", "工时", "应发工资", "社保公积金", "专项附加", "个税", "实发工资"]]
            + [[x["s"], x["employee"], x["grade"], x["hours"], x["gross"], x["social"], x["special"], x["tax"], x["net"]] for x in rows]
        }
        art = artifact(c, l, p, u, "工资导出", f"{p}-工资表给人事.json", rows)
        log(c, l, u, "工资表导出", f"{p} {len(rows)}人")
        return workbook(tables, p, u, "工资表·人事")
    if op == "invoice_carry":
        allow("制单")
        require(not c.execute("select 1 from invoice_carry where l=%s and p=%s", (l, p)).fetchone(), "本期发票税已结转")
        stats = invoice_stats(c, l, p)
        out_tax, in_tax, payable = D(stats["output_tax"]), D(stats["input_tax"]), D(stats["payable"])
        require(out_tax or in_tax, "本期没有可结转的发票税额")
        s0 = c.execute("select id from store where l=%s order by id limit 1", (l,)).fetchone()["id"]
        end = period_bounds(p)[1]
        vlines = []
        if out_tax:
            vlines += [dict(code="1122", amt=out_tax), dict(code="222101", amt=-out_tax),
                       dict(code="222101", amt=out_tax), dict(code="222103", amt=-out_tax)]
        if in_tax:
            vlines += [dict(code="222102", amt=in_tax), dict(code="2202", amt=-in_tax),
                       dict(code="222103", amt=in_tax), dict(code="222102", amt=-in_tax)]
        v = write(c, l, p, u, dict(dt=str(end), s=s0, memo=f"结转 {p} 发票增值税", source="发票", lines=vlines), fp=f"invoice-tax-{p}")
        c.execute(
            "insert into invoice_carry(l,p,voucher,output_tax,input_tax,payable,digest) values(%s,%s,%s,%s,%s,%s,%s)",
            (l, p, v["id"], out_tax, in_tax, payable, digest(stats)),
        )
        c.execute("update invoice set voucher=%s where l=%s and p=%s and voucher is null and status='正常'", (v["id"], l, p))
        log(c, l, u, "发票税结转", f"{p} 销项{out_tax} 进项{in_tax} 应纳{payable}")
        return dict(voucher=v["id"], output_tax=out_tax, input_tax=in_tax, payable=payable)
    if op == "evidence_pack":
        allow("审核", "审计")
        data = read_state(c, l, p, u, pr)
        batch = c.execute("select digest,doc from batch where l=%s and p=%s", (l, p)).fetchone()
        payload = {
            "department": "财务部", "period": p,
            "batch_digest": batch["digest"] if batch else None,
            "recon": data.get("recon_latest"),
            "recalc": data.get("recalc"),
            "diff_tickets": data.get("diff_tickets"),
            "invoice_recon": data.get("invoice_recon"),
            "audit_head": verify(c, l),
            "store_sources": data.get("store_sources"),
            "metrics": data.get("metrics"),
            "four_sheets_sha": digest(sheets(batch["doc"])) if batch else None,
        }
        art = artifact(c, l, p, u, "审计物证包", f"{p}-审计物证包.json", payload)
        return payload
    if op == "compare":
        raw = base64.b64decode(b["file"], validate=True)
        result = reconcile(compute(c, l, p), raw)
        log(c, l, u, "四表对拍", f"{p} {digest(raw)} 差异 {result['diff']}")
        return result
    if op == "template":
        return workbook({"导入模板": [template]}, p, u, "")
    if op in ("export", "four"):
        require(recon(c, l, p, u, save=False)["diff"] == 0, "四表勾稽未通过，禁止导出")
        if op == "four":
            batch = c.execute(
                "select * from batch where l=%s and p=%s", (l, p)
            ).fetchone()
            require(
                batch and digest(batch["doc"]) == batch["digest"], "请先生成月结批次"
            )
            tables = sheets(batch["doc"])
            version = "V1 · " + batch["digest"][:12]
        else:
            data = read_state(c, l, p, u, pr)
            version = "试算 V1"
            tables = sheets(data)
            tables["科目余额表"] = [
                ["编码", "科目", "期初净借", "本期借", "本期贷", "期末净借"]
            ] + [
                [x[k] for k in ("id", "title", "opening", "dr", "cr", "balance")]
                for x in data["accounts"]
            ]
            tables["凭证清单"] = [
                ["凭证号", "日期", "门店", "摘要", "金额", "状态", "审批号"]
            ] + [
                [x[k] for k in ("n", "dt", "s", "memo", "total", "status", "approval")]
                for x in data["vouchers"]
            ]
            tables["事项"] = [
                ["类别", "编号", "说明", "门店", "金额", "扣减或税额"]
            ] + [
                [x[k] for k in ("category", "num", "title", "s", "amt", "deduction")]
                for x in data["items"]
            ]
            tables["发票台账"] = [
                ["方向", "发票号码", "开票日期", "对方单位", "不含税金额", "税率%", "税额", "价税合计", "状态"]
            ] + [
                [x[k] for k in ("direction", "num", "dt", "partner", "amount", "tax_rate", "tax", "total", "status")]
                for x in data["invoices"]
            ]
            tables["固定资产清单"] = [
                ["资产编号", "资产名称", "类别", "门店", "启用日期", "原值", "累计折旧", "净值", "月折旧", "状态"]
            ] + [
                [x[k] for k in ("code", "title", "category", "s", "acquired", "original", "accum", "net", "monthly", "status")]
                for x in data["assets"]
            ]
            tables["工资表"] = [
                ["门店", "姓名", "应发工资", "社保公积金", "专项附加", "个税", "实发工资"]
            ] + [
                [x[k] for k in ("s", "employee", "gross", "social", "special", "tax", "net")]
                for x in data["payroll"]
            ]
        log(c, l, u, "导出", p + " " + version)
        return workbook(tables, p, u, version)
    if op == "quality_export":
        allow("制单", "审核", "过账", "审计")
        require(recon(c, l, p, u, save=False)["diff"] == 0, "四表勾稽未通过，禁止导出")
        data = read_state(c, l, p, u, pr)
        log(c, l, u, "质控包导出", f"{p} 四表勾稽/复算/差异/节点/物证")
        return workbook(quality_sheets(data), p, u, "质控包 V2")
    if op == "note":
        require(0 < len(b["note"].strip()) <= 300, "请填写备注")
        log(c, l, u, "月结备注", p + " " + b["note"])
        return {}
    if op == "reopen":
        require(pr["closed"], "尚未关账")
        if pr["reopen"]:
            allow("过账")
            require(pr["reopen"] != u, "需要另一岗位复核")
            c.execute(
                "update period set closed=false,reopen=null where l=%s and p=%s", (l, p)
            )
        else:
            allow("审核")
            c.execute("update period set reopen=%s where l=%s and p=%s", (u, l, p))
        log(c, l, u, "反结账复核" if pr["reopen"] else "申请反结账", p)
        return {}
    require(not pr["closed"], "已关账")
    if op == "receipt":
        allow("过账")
        require(pr["step"] in (10, 11), "不在分润核对阶段")
        paid = money(b["paid"])
        require(
            paid >= 0 and 0 < len(b["note"].strip()) <= 120, "请填写回单号或差异说明"
        )
        c.execute(
            "insert into receipt(l,p,s,partner,paid,note,actor,pay_date,receipt_no,attachment_sha) values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) on conflict(l,p,s,partner) do update set paid=excluded.paid,note=excluded.note,pay_date=excluded.pay_date,receipt_no=excluded.receipt_no,attachment_sha=excluded.attachment_sha,updated=now(),actor=excluded.actor",
            (l, p, b["s"], b["partner"], paid, b["note"], u,
             b.get("pay_date") or None, str(b.get("receipt_no", ""))[:80] or None,
             str(b.get("attachment_sha", ""))[:128] or None),
        )
        log(c, l, u, "分润回单", f"{p} {b['s']} {b['partner']} {paid} {b['note']}")
        return {}
    if op in ("next", "generate", "close"):
        step = pr["step"]
        allow("过账" if op == "close" else "审核")
        require(step == b["step"], "进度已变化，请刷新")
        ev = str(b.get("evidence", "")).strip()
        require(0 < len(ev) <= 300, "请填写节点证据（证据说明或文件名）")
        if step >= 4:
            data = read_state(c, l, p, u, pr)
            require(
                data["stores"] and all(x["qty"] for x in data["stores"]),
                "缺少已过账门店数据",
            )
            require(
                all(x["status"] in ("已过账", "已作废") for x in data["vouchers"]),
                "请先处理全部未过账凭证",
            )
        if step == 5:
            require(
                not c.execute(
                    "select 1 from period where l=%s and p<%s and step<6", (l, p)
                ).fetchone(),
                "请先定稿此前期间",
            )
            require(
                reserved(c, l, p) == 0, "仍有审批预算占用，请先完成审批事项记账或作废"
            )
            open_diff = c.execute(
                "select count(*) n from diff_ticket where l=%s and p=%s and status not in ('已双签','已调整','已归档')",
                (l, p),
            ).fetchone()["n"]
            require(open_diff == 0, "存在未双签差异工单，请先双签或调整")
            signs = c.execute(
                "select signer_role from node_confirm where l=%s and p=%s and step=6",
                (l, p),
            ).fetchall()
            have = {x["signer_role"] for x in signs}
            sname = str(b.get("store_sign_name", "")).strip()
            pname = str(b.get("supervisor_sign_name", "")).strip()
            if "门店" not in have or "督导" not in have:
                late_ok = bool(b.get("default_accept")) and datetime.now(TZ) >= cutoff(p)
                require(
                    late_ok or (sname and pname),
                    "6 号定稿需门店、督导双签；逾期未签可点默认接受并留痕",
                )
                for role, nm in (("门店", sname or "默认接受"), ("督导", pname or "默认接受")):
                    if role not in have:
                        c.execute(
                            "insert into node_confirm(l,p,step,signer_role,signer_name,decision,note) values(%s,%s,6,%s,%s,%s,%s) on conflict do nothing",
                            (l, p, role, nm, "确认" if nm != "默认接受" else "默认接受",
                             "已按时提报；6号24:00后未完成双签，默认接受我方值并留逾期记录" if nm == "默认接受" else "6号定稿双签"),
                        )
        if step >= 10:
            actual = {(x["s"], x["partner"]): x["paid"] for x in data["receipts"]}
            require(
                all((x["s"], x["partner"]) in actual for x in data["shares"]),
                "仍有分润回单缺失",
            )
            if step >= 11:
                require(
                    all(
                        actual[x["s"], x["partner"]] == x["due"] for x in data["shares"]
                    ),
                    "仍有分润差异",
                )
        if op == "close":
            require(step == 15, "节点未完成")
            c.execute(
                "insert into node_evidence(l,p,step,due_day,owner,evidence,evidence_sha,status,actor) values(%s,%s,15,%s,%s,%s,%s,'已完成',%s) on conflict do nothing",
                (l, p, NODE_DUE[14], NODE_OWNER[14], ev, digest({"step": 15, "evidence": ev, "p": p}), u),
            )
            c.execute("update period set payroll_locked=true where l=%s and p=%s", (l, p))
            c.execute("update period set closed=true where l=%s and p=%s", (l, p))
            log(c, l, u, "关账", p)
            return {}
        if op == "generate":
            require(step == 6, "需先完成定稿")
            rr = recon(c, l, p, u)
            require(rr["diff"] == 0, "四表勾稽未通过，禁止生成四表")
            make_batch(c, l, p, u)
            end = 10
        else:
            require(step < 15 and step != 6, "请生成四表或关账")
            end = step + 1
        for k in range(step + 1, end + 1):
            c.execute(
                "insert into node_evidence(l,p,step,due_day,owner,evidence,evidence_sha,status,actor) values(%s,%s,%s,%s,%s,%s,%s,'已完成',%s) on conflict do nothing",
                (l, p, k, NODE_DUE[k - 1], NODE_OWNER[k - 1], ev,
                 digest({"step": k, "evidence": ev, "p": p}), u),
            )
            log(c, l, u, "月结节点", f"{p} {k}")
        c.execute("update period set step=%s where l=%s and p=%s", (end, l, p))
        return {}
    require(not frozen(pr), "已到次月 7 日或已定稿，原期间不可回改，请在开放期间调整")
    if op == "invoice_add":
        allow("制单")
        direction = b.get("direction")
        require(direction in ("销项", "进项"), "请选择发票方向")
        num = str(b.get("num", "")).strip()
        code = str(b.get("code", "")).strip()
        partner = str(b.get("partner", "")).strip()
        memo = str(b.get("memo", "")).strip()[:180]
        require(0 < len(num) <= 30 and len(code) <= 30 and 0 < len(partner) <= 80, "请完整填写发票信息")
        dt = date.fromisoformat(b["dt"])
        require(str(dt)[:7] == p, "开票日期必须在本期间")
        amt = money(b["amount"])
        rate = money(b["tax_rate"])
        require(amt > 0 and 0 <= rate <= 100, "金额或税率有误")
        require(
            not c.execute(
                "select 1 from invoice where l=%s and direction=%s and num=%s", (l, direction, num)
            ).fetchone(),
            "该发票号码已登记",
        )
        tax = rnd(amt * rate / 100)
        c.execute(
            "insert into invoice(l,p,direction,num,code,dt,partner,amount,tax_rate,tax,total,memo) values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (l, p, direction, num, code, dt, partner, amt, rate, tax, amt + tax, memo),
        )
        log(c, l, u, "登记发票", f"{direction} {num} {partner} {amt + tax}")
        return {}
    if op == "invoice_void":
        allow("制单")
        row = c.execute(
            "select id,direction,num,status from invoice where l=%s and p=%s and id=%s for update",
            (l, p, int(b["id"])),
        ).fetchone()
        require(row and row["status"] == "正常", "发票不存在或已作废")
        c.execute("update invoice set status='作废' where l=%s and id=%s", (l, row["id"]))
        log(c, l, u, "作废发票", f"{row['direction']} {row['num']}")
        return {}
    if op == "asset_add":
        allow("审核")
        code = str(b.get("code", "")).strip()
        title = str(b.get("title", "")).strip()
        category = str(b.get("category", "")).strip()
        require(
            re.fullmatch(r"[A-Za-z0-9_-]{2,30}", code)
            and 0 < len(title) <= 60
            and 0 < len(category) <= 30,
            "请检查资产信息",
        )
        require(
            c.execute("select 1 from store where l=%s and id=%s", (l, b["s"])).fetchone(),
            "无效门店",
        )
        acquired = date.fromisoformat(b["acquired"])
        original = money(b["original"])
        salvage = money(b["salvage_rate"])
        life = int(b["life_months"])
        require(original > 0 and 0 <= salvage < 100 and 1 <= life <= 600, "原值、残值率或使用月数有误")
        require(
            not c.execute("select 1 from asset where l=%s and code=%s", (l, code)).fetchone(),
            "资产编号已存在",
        )
        c.execute(
            "insert into asset(l,code,title,category,s,acquired,original,salvage_rate,life_months) values(%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (l, code, title, category, b["s"], acquired, original, salvage, life),
        )
        log(c, l, u, "新增资产", f"{code} {title} 原值{original}")
        return {}
    if op == "asset_depreciate":
        allow("审核")
        start, end = period_bounds(p)
        rows = c.execute(
            "select * from asset where l=%s and status='在用' and acquired<%s order by id",
            (l, start),
        ).fetchall()
        cnt, total = 0, D(0)
        for a in rows:
            if c.execute(
                "select 1 from depreciation where l=%s and asset=%s and p=%s", (l, a["id"], p)
            ).fetchone():
                continue
            prior = c.execute(
                "select coalesce(sum(amount),0) x from depreciation where l=%s and asset=%s",
                (l, a["id"]),
            ).fetchone()["x"]
            base = rnd(D(a["original"]) * (100 - D(a["salvage_rate"])) / 100)
            left = base - D(prior)
            if left <= 0:
                continue
            monthly = rnd(base / D(a["life_months"]))
            amt = min(monthly, left)
            if amt <= 0:
                continue
            v = write(
                c,
                l,
                p,
                "系统",
                dict(
                    dt=str(end),
                    s=a["s"],
                    memo=f"计提 {p} 折旧 · {a['code']} {a['title']}"[:180],
                    source="折旧",
                    lines=[
                        dict(code="6605", amt=amt, dim={"费用类型": "折旧", "项目": a["code"]}),
                        dict(code="1602", amt=-amt),
                    ],
                ),
                fp=f"depr-{a['id']}-{p}",
            )
            c.execute(
                "insert into depreciation(l,asset,p,amount,voucher) values(%s,%s,%s,%s,%s)",
                (l, a["id"], p, amt, v["id"]),
            )
            cnt += 1
            total += amt
        log(c, l, u, "计提折旧", f"{p} {cnt}项 {total}")
        return dict(count=cnt, total=total)
    if op == "payroll_add":
        allow("制单")
        require(not pr["payroll_locked"], "工资表已锁定，如需修改请先解锁（10号锁表）")
        employee = str(b.get("employee", "")).strip()
        employee_id = b.get("employee_id")
        grade = b.get("grade")
        hours = money(b.get("hours") or 0)
        if employee_id:
            er = c.execute(
                "select * from employee where l=%s and id=%s", (l, int(employee_id))
            ).fetchone()
            require(er and er["status"] == "在职", "员工不存在或已离职")
            employee = er["name"]
            grade = er["grade"]
            if not b.get("s"):
                b["s"] = er["s"]
        require(
            re.fullmatch(r"MF[0-9]{3,6}", b["s"])
            and c.execute("select 1 from store where l=%s and id=%s", (l, b["s"])).fetchone()
            and 0 < len(employee) <= 30,
            "请检查门店和姓名",
        )
        if not b.get("gross") and hours > 0 and grade:
            gr = c.execute(
                "select * from payroll_grade where l=%s and level=%s", (l, int(grade))
            ).fetchone()
            require(gr, "职级无效")
            hourly = D(gr["fixed_hourly"]) if D(gr["fixed_hourly"]) > 0 else D(gr["guaranteed_hourly"])
            gross = money(hours * hourly)
        else:
            gross = money(b["gross"])
        social = money(b.get("social") or 0)
        special = money(b.get("special") or 0)
        require(gross > 0 and social >= 0 and special >= 0 and social + special < gross, "工资项目金额有误")
        require(
            not c.execute(
                "select 1 from payroll where l=%s and p=%s and employee=%s", (l, p, employee)
            ).fetchone(),
            "该员工本期工资已录入",
        )
        tax = payroll_tax(c, l, p, employee, gross, social, special)
        net = gross - social - tax
        require(net >= 0, "实发工资为负，请检查")
        c.execute(
            "insert into payroll(l,p,s,employee,gross,social,special,tax,net,employee_id,grade,hours) values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (l, p, b["s"], employee, gross, social, special, tax, net,
             int(employee_id) if employee_id else None,
             int(grade) if grade else None, hours),
        )
        log(c, l, u, "录入工资", f"{p} {employee} 应发{gross} 实发{net}")
        return {}
    if op == "payroll_voucher":
        allow("制单")
        rows = c.execute(
            "select * from payroll where l=%s and p=%s and voucher is null order by s,id", (l, p)
        ).fetchall()
        require(rows, "本期工资凭证已全部生成或尚未录入工资")
        end = period_bounds(p)[1]
        made = 0
        for store in sorted({x["s"] for x in rows}):
            group = [x for x in rows if x["s"] == store]
            gross = sum((x["gross"] for x in group), D(0))
            net = sum((x["net"] for x in group), D(0))
            tax = sum((x["tax"] for x in group), D(0))
            social = sum((x["social"] for x in group), D(0))
            vlines = [
                dict(code="6402", amt=gross, dim={"费用类型": "工资"}),
                dict(code="2211", amt=-net),
                dict(code="2221", amt=-tax),
                dict(code="2241", amt=-social),
            ]
            vlines = [x for x in vlines if x["amt"]]
            v = write(
                c,
                l,
                p,
                u,
                dict(
                    dt=str(end),
                    s=store,
                    memo=f"计提 {p} 工资（{len(group)}人）",
                    source="工资",
                    lines=vlines,
                ),
                fp=f"payroll-{p}-{store}",
            )
            c.execute(
                "update payroll set voucher=%s where l=%s and p=%s and s=%s and voucher is null",
                (v["id"], l, p, store),
            )
            made += 1
        log(c, l, u, "生成工资凭证", f"{p} {made}张")
        return dict(count=made)
    if op == "store":
        allow("审核")
        require(
            re.fullmatch("MF[0-9]{3,6}", b["s"])
            and b["title"].strip()
            and b["area"].strip(),
            "请检查门店信息",
        )
        dt = date.fromisoformat(b["opened"])
        require(
            not c.execute(
                "select 1 from period where l=%s and step>=6 and p>=%s",
                (l, str(dt)[:7]),
            ).fetchone(),
            "不可改变历史已定稿范围",
        )
        c.execute(
            "insert into store(l,id,title,area,opened,wc_code,status,confirm_status,alias) values(%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (l, b["s"], b["title"], b["area"], dt, b.get("wc_code") or None,
             b.get("status") or "在营", b.get("confirm_status") or "已确认", b.get("alias") or None),
        )
        log(c, l, u, "新增门店", b["s"])
        return {}
    if op == "contract":
        allow("审核")
        require(b["partner"].strip(), "缺少合伙人")
        rate, floor, t, e = [
            money(b[k]) for k in ("rate", "floor_amt", "threshold", "extra")
        ]
        tiers = b.get("tiers") or []
        require(isinstance(tiers, list) and len(tiers) <= 20, "阶梯配置无效")
        tier_sum = sum((money(x.get("rate") or 0) for x in tiers), D(0))
        used = c.execute(
            "select coalesce(sum(rate+extra),0) x from contract where l=%s and p=%s and s=%s",
            (l, p, b["s"]),
        ).fetchone()["x"]
        used_tier = c.execute(
            "select coalesce(sum(t.rate),0) x from contract_tier t where t.l=%s and t.p=%s and t.s=%s",
            (l, p, b["s"]),
        ).fetchone()["x"]
        require(used + used_tier + rate + e + tier_sum <= 100, "该店分润上限超过 100%")
        require(
            c.execute(
                "select 1 from store where l=%s and id=%s and opened<(%s::date + interval '1 month')",
                (l, b["s"], p + "-01"),
            ).fetchone(),
            "无效门店",
        )
        cno = str(b.get("contract_no") or f"HT-{p}-{b['s']}-{b['partner']}")[:40]
        c.execute(
            "insert into contract(l,p,s,partner,rate,floor_amt,threshold,extra,contract_no,confirmed,signed_date,min_return,tail_owner,carry_months) values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (l, p, b["s"], b["partner"], rate, floor, t, e, cno,
             bool(b.get("confirmed", True)), b.get("signed_date") or None,
             money(b.get("min_return") or 0), str(b.get("tail_owner") or "门店")[:20],
             int(b.get("carry_months") or 0)),
        )
        for i, x in enumerate(tiers):
            c.execute(
                "insert into contract_tier(l,p,s,partner,seq,threshold,rate) values(%s,%s,%s,%s,%s,%s,%s)",
                (l, p, b["s"], b["partner"], i + 1, money(x.get("threshold") or 0), money(x.get("rate") or 0)),
            )
        log(c, l, u, "登记分润规则", p + " " + b["s"] + " " + cno)
        return {}
    if op == "budget":
        allow("审核")
        amt = money(b["amt"])
        require(
            amt > 0 and amt >= spent(c, l, p) + reserved(c, l, p),
            "预算须为正且覆盖已发生和占用金额",
        )
        c.execute("update period set budget=%s where l=%s and p=%s", (amt, l, p))
        log(c, l, u, "设定预算", f"{p} {amt}")
        return {}
    if op in ("approval_import", "approval_voucher"):
        if op == "approval_import":
            allow("制单")
            flows = {"费用", "借款", "还款"}
            rows = b.get("rows")
            require(isinstance(rows, list) and 0 < len(rows) <= 500, "请提供审批清单")
            done = skipped = 0
            errs = []
            for i, r in enumerate(rows):
                try:
                    num = str(r.get("num", "")).strip()
                    cat = str(r.get("approval_item") or r.get("category") or "").strip()
                    summary = str(r.get("summary", "")).strip()
                    amt = money(r["amount"])
                    ded = money(r.get("deduction") or 0)
                    s = str(r.get("s", "")).strip()
                    flow = str(r.get("flow_type") or "费用").strip()
                    require(num and cat and summary and s, "缺少审批号/事项/概要/门店")
                    require(amt > 0, "0 金额闸门：审批金额必须大于 0")
                    require(flow in flows, "三分法类型无效")
                    require(c.execute("select 1 from store where l=%s and id=%s", (l, s)).fetchone(), "无效门店")
                    if c.execute("select 1 from inbox where l=%s and num=%s and category='审批'", (l, num)).fetchone():
                        skipped += 1
                        continue
                    if flow == "费用" and pr["budget"] > 0:
                        require(spent(c, l, p) + reserved(c, l, p) + amt <= pr["budget"], "预算可用余额不足")
                    c.execute(
                        "insert into inbox(l,p,category,num,title,amt,deduction,s,flow_type,approval_item,summary) values(%s,%s,'审批',%s,%s,%s,%s,%s,%s,%s,%s)",
                        (l, p, num, summary, amt, ded, s, flow, cat, summary),
                    )
                    done += 1
                except Exception as ex:
                    errs.append(f"第{i+1}行：" + getattr(ex, "detail", str(ex)))
            log(c, l, u, "审批导入", f"{p} 导入{done} 跳过{skipped} 错{len(errs)}")
            return dict(imported=done, skipped=skipped, errors=errs[:20])
        allow("制单")
        num = str(b["num"]).strip()
        row = c.execute(
            "select * from inbox where l=%s and p=%s and category='审批' and num=%s for update",
            (l, p, num),
        ).fetchone()
        require(row, "审批事项不存在")
        old = c.execute("select id from voucher where l=%s and approval=%s and status<>'已作废'", (l, num)).fetchone()
        require(not old, "该审批已生成凭证")
        flow = row["flow_type"] or "费用"
        amt = D(row["amt"])
        vlines = {
            "费用": [dict(code="6602", amt=amt, dim={"费用类型": row["approval_item"] or "审批费用"}),
                     dict(code="1002", amt=-amt)],
            "借款": [dict(code="1002", amt=amt), dict(code="2241", amt=-amt)],
            "还款": [dict(code="2241", amt=amt), dict(code="1002", amt=-amt)],
        }[flow]
        v = write(c, l, p, u, dict(dt=str(date.today() if str(date.today())[:7] == p else period_bounds(p)[1]),
                                   s=row["s"], memo=f"审批 {num} {row['title']}"[:180], source="审批",
                                   approval=num, lines=vlines, draft=True), fp=f"approval-{num}")
        log(c, l, u, "审批转凭证", f"{p} {num} 记-{v['n']} 草稿")
        return dict(voucher=v["id"], n=v["n"], flow=flow)
    if op == "item":
        allow("制单")
        require(
            b["category"] in ["审批", "资产", "工资", "发票"]
            and b["num"].strip()
            and b["title"].strip(),
            "请完整填写事项",
        )
        if b["category"] == "审批" and pr["budget"] > 0:
            require(
                spent(c, l, p) + reserved(c, l, p) + money(b["amt"]) <= pr["budget"],
                "预算可用余额不足，请先调整预算",
            )
        require(
            not c.execute(
                "select 1 from voucher where l=%s and approval=%s", (l, b["num"])
            ).fetchone(),
            "该编号已关联凭证",
        )
        c.execute(
            "insert into inbox values(%s,%s,%s,%s,%s,%s,%s,%s)",
            (
                l,
                p,
                b["category"],
                b["num"],
                b["title"],
                money(b["amt"]),
                money(b["deduction"]),
                b["s"],
            ),
        )
        log(c, l, u, "登记事项", p + " " + b["num"])
        return {}
    if op == "write":
        allow("制单")
        require(re.fullmatch("[a-zA-Z0-9-]{8,80}", b["key"]), "缺少请求编号")
        return write(c, l, p, u, b, fp="manual-" + b["key"], account=account)
    if op in ("preview", "import"):
        allow("制单")
        raw = base64.b64decode(b["file"], validate=True)
        rows = read_excel(raw)
        errors = []
        seen = set()
        approvals = set()
        total = 0
        for i, row in enumerate(rows, 2):
            try:
                key, dt, s, memo, dr, cr, amount, ap = [
                    str(v).strip() if v is not None else "" for v in row
                ]
                fp = "excel-" + key
                require(
                    key
                    and key not in seen
                    and not c.execute(
                        "select 1 from voucher where l=%s and fingerprint=%s", (l, fp)
                    ).fetchone(),
                    "单号缺失或重复",
                )
                seen.add(key)
                require(not ap or ap not in approvals, "审批号重复")
                approvals.add(ap)
                a = money(amount)
                require(a > 0, "金额须大于零")
                total += a
                write(
                    c,
                    l,
                    p,
                    u,
                    dict(
                        dt=dt.split(" ")[0],
                        s=s,
                        memo=memo,
                        source="审批" if ap else "Excel",
                        approval=ap,
                        lines=[dict(code=dr, amt=a), dict(code=cr, amt=-a)],
                    ),
                    fp=fp,
                    check=op == "preview",
                )
            except (HTTPException, ValueError, ArithmeticError) as ex:
                errors.append(f"第 {i} 行 · " + getattr(ex, "detail", "日期或金额无效"))
        if op == "import":
            require(rows and not errors, "导入回滚 " + str(errors[:4]))
        log(c, l, u, op, f"{p} {digest(raw)} {len(rows)}")
        return dict(count=len(rows), total=total, errors=errors)
    if op in ("提交", "审核", "过账", "作废", "红冲"):
        allow(
            {
                "提交": "制单",
                "审核": "审核",
                "过账": "过账",
                "作废": "制单",
                "红冲": "制单",
            }[op]
        )
        v = c.execute(
            "select * from voucher where id=%s and l=%s for update", (int(b["id"]), l)
        ).fetchone()
        require(
            v and (v["p"] == p or op == "红冲" and v["p"] <= p), "凭证不存在或期间不符"
        )
        if op == "红冲":
            require(v["status"] == "已过账" and not v["rev"], "只可冲销已过账原凭证")
            return write(
                c,
                l,
                p,
                u,
                dict(
                    dt=b["dt"],
                    s=v["s"],
                    source="红冲",
                    memo=f"红冲 {v['p']} 记-{v['n']} · " + v["memo"][:135],
                    lines=[dict(x, amt=-x["amt"]) for x in lines(c, l, v["id"])],
                ),
                rev=v["id"],
            )
        old, new = {
            "提交": (["草稿"], "待审核"),
            "作废": (["草稿", "待审核", "待过账"], "已作废"),
            "审核": (["待审核"], "待过账"),
            "过账": (["待过账"], "已过账"),
        }[op]
        require(v["status"] in old, "凭证状态已变化")
        require(not v["rev"] or op != "作废", "红冲单须完成复核")
        c.execute(
            "update voucher set status=%s,reviewer=%s,poster=%s where id=%s",
            (
                new,
                u if op == "审核" else v["reviewer"],
                u if op == "过账" else None,
                v["id"],
            ),
        )
        if op == "过账" and pr["budget"] > 0:
            require(
                spent(c, l, p) + reserved(c, l, p) <= pr["budget"],
                "过账后超出预算，请先调整额度",
            )
        log(c, l, u, op, f"{p} 记-{v['n']}")
        return {}
    require(False, "无效操作")


@app.post("/api/{op}")
def api(op: str, b: dict, request: Request, response: Response):
    try:
        with db() as c:
            u = session(c, request, b, response, op)
            if isinstance(u, dict):
                return u
            out = run(c, u, op, b, getattr(request.state, "account", None), getattr(request.state, "sid", None))
            if isinstance(out, Response):
                return out
            return JSONResponse(json.loads(json.dumps(out, default=str)))
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409, "记录已存在，请勿重复提交")
    except (
        ValueError,
        TypeError,
        KeyError,
        ArithmeticError,
        AttributeError,
        psycopg.IntegrityError,
        psycopg.DataError,
    ):
        raise HTTPException(422, "数据未保存，请检查日期、金额、编号与必填字段")


@app.get("/healthz")
def healthz():
    try:
        with db() as c:
            c.execute("select 1")
        return {"status": "ok", "time": datetime.now().isoformat(timespec="seconds")}
    except Exception:
        return JSONResponse({"status": "error"}, status_code=503)


if os.getenv("ASTRAEA_TEST") != "1" and os.getenv("ASTRAEA_DISABLE_SCHEDULER") != "1":
    threading.Thread(target=backup_scheduler, daemon=True, name="auto-backup").start()


app.mount(
    "/", StaticFiles(directory=ROOT / "dist", html=True, check_dir=False), name="ui"
)
