"""Local launcher. Private PostgreSQL socket, no TCP database listener."""

from pathlib import Path
import os, sys, time, subprocess, urllib.request, json, signal, getpass
from engine import DATA, ROOT, init, roles

os.umask(0o077)
folder = DATA / "db"
folder.mkdir(parents=True, exist_ok=True, mode=0o700)
folder.chmod(0o700)
pg = folder / "data"
port = int(os.getenv("ASTRAEA_PORT", "18766"))
url = f"http://127.0.0.1:{port}"
pidfile = DATA / "web.pid"


def pgctl(*args, **kw):
    return subprocess.run(["pg_ctl", "-D", str(pg), *args], **kw)


def ready():
    try:
        r = urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
            urllib.request.Request(
                url + "/api/mode",
                b"{}",
                {"X-Astraea": "1", "Content-Type": "application/json"},
            ),
            timeout=2,
        )
        return json.load(r).get("demo") == not_secure()
    except Exception:
        return False


def not_secure():
    return not (DATA / "accounts.json").exists()


def stop():
    if pidfile.exists():
        pid = int(pidfile.read_text())
        cmd = subprocess.run(
            ["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True
        ).stdout
        if f"uvicorn server:app --host 127.0.0.1 --port {port}" in cmd:
            os.kill(pid, signal.SIGTERM)
            for _ in range(60):
                try:
                    os.kill(pid, 0)
                except ProcessLookupError:
                    break
                time.sleep(0.1)
        pidfile.unlink()
    if pg.exists() and pgctl("status", capture_output=True).returncode == 0:
        pgctl("stop", "-m", "fast", check=True)
    print("工作台已停止，账套数据已保留。")


def start():
    if os.getenv("ASTRAEA_SECURE") == "1" and not_secure():
        if pg.exists():
            raise SystemExit("岗位配置缺失，停止启动以保护账套。")
        from argon2 import PasswordHasher

        secrets = {}
        for role in roles:
            key = getpass.getpass(f"请设置{role}岗位独立口令（12 位以上） ")
            if (
                len(key) < 12
                or key in secrets.values()
                or getpass.getpass("再次输入 ") != key
            ):
                raise SystemExit("口令长度不足、重复或不一致。")
            secrets[role] = key
        (DATA / "accounts.json").write_text(
            json.dumps({r: PasswordHasher().hash(k) for r, k in secrets.items()})
        )
    if ready():
        if not pidfile.exists():
            raise SystemExit("本机端口已被其他实例使用。")
        return
    if not pg.exists():
        subprocess.run(
            [
                "initdb",
                "-D",
                str(pg),
                "-U",
                "astraea",
                "-E",
                "UTF8",
                "--locale=C",
                "--auth-local=trust",
                "--auth-host=reject",
            ],
            check=True,
        )
    if pgctl("status", capture_output=True).returncode != 0:
        pgctl(
            "-o",
            f"-k '{folder}' -h '' -p 55487",
            "-l",
            str(folder / "log"),
            "start",
            check=True,
        )
    init()
    with (DATA / "service.log").open("a") as out:
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "server:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--no-access-log",
            ],
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=out,
            start_new_session=True,
        )
        for _ in range(90):
            if proc.poll() != None:
                break
            if ready():
                pidfile.write_text(str(proc.pid))
                return
            time.sleep(0.2)
    raise SystemExit("启动未完成，请检查 " + str(DATA / "service.log"))


if __name__ == "__main__":
    if "stop" in sys.argv:
        stop()
    elif "backup" in sys.argv:
        from datetime import datetime

        start()
        target = DATA / "backups" / datetime.now().strftime("%Y%m%d-%H%M%S.dump")
        target.parent.mkdir(exist_ok=True)
        subprocess.run(
            [
                "pg_dump",
                "-h",
                str(folder),
                "-p",
                "55487",
                "-U",
                "astraea",
                "--exclude-table-data=sessions",
                "-Fc",
                "-f",
                str(target),
                "postgres",
            ],
            check=True,
        )
        subprocess.run(
            ["pg_restore", "--list", str(target)], stdout=subprocess.DEVNULL, check=True
        )
        print("本机备份已生成", target)
    else:
        start()
        print("Astraea Finance 财务管理工作台", url)
        if "headless" not in sys.argv:
            subprocess.run(["open", url])
