import React, {
  useState as state,
  useEffect as effect,
  useRef as ref,
} from "react";
import { createRoot } from "react-dom/client";
import {
  LayoutDashboard,
  Files,
  CalendarCheck2,
  ChartNoAxesCombined,
  ChartPie,
  Wallet,
  Layers,
  Settings,
  PanelsTopLeft,
  Building2,
  ChevronDown,
  ChevronRight,
  ArrowUpRight,
  ArrowDownRight,
  Plus,
  Download,
  Upload,
  Search,
  Bell,
  CalendarDays,
  RefreshCw,
  X,
  Check,
  ArrowRight,
  Store,
  BookOpen,
  GitBranch,
  ShieldCheck,
  PanelLeft,
  FileText,
  Landmark,
  ClipboardList,
  LockKeyhole,
  LogOut,
  AlertCircle,
  Ellipsis,
  Coins,
  Printer,
  BookMarked,
  ChevronLeft,
} from "lucide-react";
import { Brand, Waves, Jewel } from "./Art";
import * as ec from "echarts/core";
import { LineChart } from "echarts/charts";
import { TooltipComponent, GridComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import "./style.css";
ec.use([LineChart, TooltipComponent, GridComponent, CanvasRenderer]);
const pages = [
  "工作台",
  "凭证管理",
  "账簿查询",
  "月结中心",
  "分润管理",
  "财务报表",
  "门店损益",
  "预算管理",
  "事项中心",
  "发票税务",
  "固定资产",
  "薪酬管理",
  "系统设置",
  "质控中心",
  "数据口径",
  "会员储值",
  "银企对账",
  "期初与年结",
  "系统集成",
];
const icons = [
  LayoutDashboard,
  Files,
  BookOpen,
  CalendarCheck2,
  Coins,
  ChartNoAxesCombined,
  Store,
  Wallet,
  Layers,
  FileText,
  Landmark,
  ClipboardList,
  Settings,
  ShieldCheck,
  GitBranch,
  Wallet,
  Landmark,
  Coins,
  PanelsTopLeft,
];
const steps = [
  "股东占比",
  "图书文创",
  "门店填报",
  "督导审核",
  "财务审核",
  "确认定稿",
  "月度报表",
  "月度汇总",
  "类别汇总",
  "分润明细",
  "分润回单",
  "工资提取",
  "差异核对",
  "分润汇总",
  "收益回报",
];
const days = [1, 1, 1, 2, 5, 6, 7, 7, 8, 8, 9, 10, 11, 12, 14];
const fmt = (x: any) =>
  x == null
    ? "—"
    : Number(x).toLocaleString("en-US", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      });
const sum = (a, k) => a.reduce((s, x) => s + Number(x[k] || 0), 0);
const num = (n) => "记-" + String(n).padStart(4, "0");
const colors = [
  "#356df6",
  "#24c9b6",
  "#ffac51",
  "#9078f9",
  "#62bbff",
  "#f88182",
  "#a2b1cc",
];
const now = new Date(),
  today = [
    now.getFullYear(),
    String(now.getMonth() + 1).padStart(2, "0"),
    String(now.getDate()).padStart(2, "0"),
  ].join("-");
const byteFile = (file) =>
  new Promise<string>((resolve, reject) => {
    let rd = new FileReader();
    rd.onload = () => resolve(String(rd.result).split(",")[1]);
    rd.onerror = () => reject(Error("读取失败"));
    rd.readAsDataURL(file);
  });
const sheetFile = async (file) => {
  if (file.size > 5000000) throw Error("文件请控制在 5 MB 以内");
  return byteFile(file);
};
async function call(action, body: any = {}) {
  const r = await fetch("/api/" + action, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Astraea": "1" },
    body: JSON.stringify(body),
  });
  if (r.status === 401) window.dispatchEvent(new Event("expired"));
  if (!r.ok)
    throw Error(
      (await r.json().catch(() => ({}))).detail ||
        "请求失败，请检查服务或文件大小",
    );
  if (r.headers.has("Content-Disposition")) {
    let a = document.createElement("a");
    a.href = URL.createObjectURL(await r.blob());
    a.download = decodeURIComponent(
      r.headers.get("Content-Disposition")!.split("''")[1],
    );
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
    return;
  }
  return r.json();
}
function Tag({ children }: any) {
  return (
    <span
      className={
        "tag " +
        (["已过账", "已完成", "平衡", "相符", "已关联"].includes(children)
          ? "ok"
          : ["待审核", "差异", "缺报", "待确认"].includes(children)
            ? "warn"
            : "")
      }
    >
      {children}
    </span>
  );
}
function Tabs({ items, v, set }: any) {
  return (
    <div className="tabs">
      {items.map((x) => (
        <button key={x} className={v === x ? "sel" : ""} onClick={() => set(x)}>
          {x}
        </button>
      ))}
    </div>
  );
}
function Card({ title, tool, children, cls = "" }: any) {
  return (
    <section className={"card " + cls}>
      {title && (
        <header>
          <h3>{title}</h3>
          {tool}
        </header>
      )}
      {children}
    </section>
  );
}
function Table({
  cols,
  rows,
  on,
  limit = 15,
  blank = "暂无记录",
  tools = null,
  initial = "",
  search = true,
}: any) {
  const [q, Q] = state(initial),
    [idx, I] = state(0),
    [sort, S] = state([null, 1]);
  const data = rows.filter(
    (row) =>
      !q ||
      row.slice(0, cols.length).some((v) =>
        String(
          React.isValidElement<any>(v) ? (v.props.children ?? "") : (v ?? ""),
        )
          .toLowerCase()
          .includes(q.toLowerCase()),
      ),
  );
  if (sort[0] != null)
    data.sort((a, b) =>
      typeof a[sort[0]] === "number"
        ? (a[sort[0]] - b[sort[0]]) * sort[1]
        : String(a[sort[0]]).localeCompare(String(b[sort[0]]), "zh-CN", {
            numeric: true,
          }) * sort[1],
    );
  const max = Math.max(0, Math.ceil(data.length / limit) - 1),
    pg = Math.min(max, idx);
  return (
    <>
      {search && (
        <div className="row bar">
          <label className="find">
            <Search />
            <input
              placeholder="搜索当前列表"
              value={q}
              onChange={(e) => {
                Q(e.target.value);
                I(0);
              }}
            />
          </label>
          {tools}
          <small className="push">{data.length} 条记录</small>
        </div>
      )}
      <div className="scroll">
        <table>
          <thead>
            <tr>
              {cols.map((c, j) => (
                <th
                  key={j}
                  onClick={() => S([j, sort[0] === j ? -sort[1] : 1])}
                >
                  {c}
                  {sort[0] === j ? (sort[1] > 0 ? " ↑" : " ↓") : ""}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.slice(pg * limit, (pg + 1) * limit).map((row, i) => (
              <tr
                className={on ? "click" : ""}
                key={i}
                onClick={() => on?.(row[row.length - 1])}
              >
                {row.slice(0, cols.length).map((v, j) => (
                  <td
                    key={j}
                    className={
                      typeof v === "number"
                        ? "money " + (v < 0 ? "red" : "")
                        : ""
                    }
                  >
                    {typeof v === "number" ? fmt(v) : (v ?? "—")}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!data.length && <div className="empty">{blank}</div>}
      {max > 0 && (
        <div className="row pager">
          <button disabled={!pg} onClick={() => I(pg - 1)}>
            <ChevronLeft />
          </button>
          {pg + 1} / {max + 1}
          <button disabled={pg >= max} onClick={() => I(pg + 1)}>
            <ChevronRight />
          </button>
        </div>
      )}
    </>
  );
}
function Trend({ d, drill }: any) {
  const [range, R] = state("本月"),
    holder = ref(null);
  effect(() => {
    let pts = d.trend.filter((x) =>
      range === "全年"
        ? x.dt.startsWith(d.period.p.slice(0, 4))
        : x.dt.startsWith(d.period.p),
    );
    if (range === "近7日") pts = pts.slice(-7);
    if (range === "全年")
      pts = d.periods
        .filter(
          (t) => t.p.startsWith(d.period.p.slice(0, 4)) && t.p <= d.period.p,
        )
        .reverse()
        .map((t) => {
          const a = pts.filter((x) => x.dt.startsWith(t.p));
          return { dt: t.p, income: sum(a, "income"), cost: sum(a, "cost") };
        });
    const chart = ec.init(holder.current);
    chart.setOption({
      animationDuration: matchMedia("(prefers-reduced-motion: reduce)").matches
        ? 0
        : 450,
      grid: { top: 18, left: 8, right: 18, bottom: 5, containLabel: true },
      tooltip: {
        trigger: "axis",
        confine: true,
        borderWidth: 0,
        backgroundColor: "#152849ef",
        textStyle: { color: "white", fontSize: 12 },
        valueFormatter: (v) => fmt(v * 10000) + " 元",
      },
      xAxis: {
        type: "category",
        boundaryGap: false,
        data: pts.map((x) => x.dt),
        axisTick: { show: false },
        axisLine: { show: false },
        axisLabel: {
          color: "#8492ab",
          margin: 14,
          fontSize: 11,
          formatter: (v) =>
            range === "全年" ? v.slice(5) + "月" : v.slice(5).replace("-", "/"),
          interval: "auto",
          hideOverlap: true,
        },
      },
      yAxis: {
        type: "value",
        splitNumber: 4,
        axisLabel: { color: "#8492ab", fontSize: 11 },
        splitLine: { lineStyle: { type: "dashed", color: "#e7edf7" } },
      },
      series: ["income", "cost"].map((k, i) => {
        const c = i ? "#12bba9" : "#326dfb";
        return {
          type: "line",
          name: i ? "支出" : "收入",
          data: pts.map((x) => +x[k] / 10000),
          smooth: 0.34,
          symbol: "circle",
          showSymbol: pts.length === 1,
          symbolSize: 8,
          lineStyle: { width: 2.7, color: c },
          itemStyle: { color: c, borderWidth: 2, borderColor: "#fff" },
          areaStyle: {
            color: new ec.graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: c + (i ? "3a" : "58") },
              { offset: 1, color: c + "03" },
            ]),
          },
        };
      }),
    });
    chart.getZr().on("click", (e) => {
      const pt = [e.offsetX, e.offsetY];
      if (chart.containPixel("grid", pt)) {
        const i = chart.convertFromPixel({ seriesIndex: 0 }, pt)[0];
        if (pts[i]) drill(pts[i].dt);
      }
    });
    const ob = new ResizeObserver(() => chart.resize());
    ob.observe(holder.current);
    return () => {
      ob.disconnect();
      chart.dispose();
    };
  }, [range, d]);
  return (
    <Card
      title="收支趋势"
      cls="trend"
      tool={<Tabs items={["近7日", "本月", "全年"]} v={range} set={R} />}
    >
      <div className="row legend">
        <small>单位（万元）</small>
        <span className="push">
          <i />
          收入
        </span>
        <span>
          <i style={{ background: "#12bba9" }} />
          支出
        </span>
      </div>
      <div className="canvas" ref={holder} />
    </Card>
  );
}
function Donut({ d, jump }: any) {
  const [inc, C] = state(false),
    [hover, H] = state(-1);
  let data = d.accounts
    .filter((x) => x.kind === (inc ? "收入" : "支出"))
    .map((x) => ({ ...x, val: (inc ? -1 : 1) * (x.dr - x.cr) }))
    .filter((x) => x.val > 0)
    .sort((a, b) => b.val - a.val);
  if (data.length > 5)
    data = [
      ...data.slice(0, 4),
      { title: "其他支出", val: sum(data.slice(4), "val"), id: "" },
    ];
  const total = sum(data, "val");
  let start = -1.57;
  const paths = data.map((x, j) => {
    let a = start + 0.014,
      b = (start += (x.val / total) * Math.PI * 2) - 0.014;
    b = Math.max(a + 0.001, b);
    const pt = (r, t) =>
      [108 + r * Math.cos(t), 108 + r * Math.sin(t)].join(" ");
    return (
      "M" +
      pt(96, a) +
      "A96 96 0 " +
      (b - a > Math.PI ? 1 : 0) +
      " 1 " +
      pt(96, b) +
      "L" +
      pt(64, b) +
      "A64 64 0 " +
      (b - a > Math.PI ? 1 : 0) +
      " 0 " +
      pt(64, a) +
      "Z"
    );
  });
  return (
    <Card
      title={inc ? "收入构成" : "支出构成"}
      cls="composition"
      tool={
        <button className="text" onClick={() => C(!inc)}>
          <RefreshCw size={14} />
          切换{inc ? "支出" : "收入"}
        </button>
      }
    >
      <div className="donutrow">
        <div className="ring" key={String(inc)}>
          <svg viewBox="0 0 216 223">
            <defs>
              {colors.map((c, i) => (
                <linearGradient key={i} id={"r" + i} x2=".9" y2="1">
                  <stop
                    stopColor={
                      ["#70a2ff", "#5ce4cf", "#ffcb7d", "#b59fff", "#92dcff"][i]
                    }
                  />
                  <stop offset=".85" stopColor={c} />
                </linearGradient>
              ))}
            </defs>
            <circle
              cx="108"
              cy="108"
              r="104"
              fill="none"
              stroke="#e3ebf8"
              strokeWidth="2"
              strokeDasharray="1 5"
            />
            {paths.map((p, i) => (
              <path
                key={i}
                d={p}
                fill={colors[i]}
                transform="translate(0,6)"
                style={{ filter: "brightness(.86)" }}
              />
            ))}
            {paths.map((p, i) => (
              <path
                key={i}
                d={p}
                onClick={() => jump(data[i].id)}
                onMouseEnter={() => H(i)}
                onMouseLeave={() => H(-1)}
                fill={"url(#r" + i + ")"}
                transform={hover === i ? "translate(0,-4)" : ""}
              />
            ))}
          </svg>
          <div>
            <small>{data[hover]?.title || "合计"}（万元）</small>
            <b>{fmt((data[hover]?.val ?? total) / 10000)}</b>
          </div>
        </div>
        <div className="keys">
          {data.map((x, i) => (
            <button
              key={i}
              onMouseEnter={() => H(i)}
              onMouseLeave={() => H(-1)}
              onClick={() => jump(x.id)}
            >
              <i style={{ background: colors[i] }} />
              {x.title}
              <b>{fmt((100 * x.val) / total)}%</b>
            </button>
          ))}
          {!total && <small>暂无正发生额</small>}
        </div>
      </div>
    </Card>
  );
}
function Rail({ pr, go }: any) {
  const k = pr.step;
  return (
    <Card
      cls="rail"
      title={
        <span>
          月结进度 <em>{pr.p.replace("-", " 年 ")} 月</em>
        </span>
      }
      tool={
        <div className="row">
          <strong>
            {k} <small>/ 15</small>
          </strong>
          <button className="text" onClick={go}>
            进入月结 <ChevronRight />
          </button>
        </div>
      }
    >
      <div className="railsteps">
        {steps.map((x, i) => (
          <button
            key={i}
            onClick={go}
            className={i < k ? "done" : i === k ? "active" : ""}
          >
            <span>{i < k ? <Check size={14} /> : i + 1}</span>
            {x}
          </button>
        ))}
      </div>
    </Card>
  );
}
const storeName = (d, s) => d.stores.find((x) => x.id === s)?.title || s;
function Dashboard({ d, go, inspect, period, show }: any) {
  let a = d.summary,
    p = d.period.p;
  let last = d.periods.find(
      (x) =>
        x.p ===
        new Date(Date.UTC(+p.slice(0, 4), +p.slice(5) - 2, 1))
          .toISOString()
          .slice(0, 7),
    ),
    prev = d.trend.filter((x) => x.dt.startsWith(last?.p || "-")),
    pr = last && !last.closed ? last : d.period;
  let pi = sum(prev, "income"),
    pc = sum(prev, "cost"),
    budget = +d.period.budget;
  const kpis = [
    ["本月收入", +a.income, pi, 6],
    ["本月支出", +a.cost, pc, 2],
    ["本月净利润", +a.profit, pi - pc, 5],
    ["现金余额", +a.cash, +a.start, 2],
    [
      "预算执行率",
      budget ? (100 * a.cost) / budget : null,
      last?.budget > 0 ? (100 * pc) / last.budget : 0,
      7,
    ],
  ];
  let work = d.vouchers.filter((x) =>
    ["待审核", "待过账", "草稿"].includes(x.status),
  );
  let top = d.stores
    .slice()
    .sort((a, b) => b.profit - a.profit)
    .slice(0, 5);
  return (
    <>
      <div className="kpis">
        {kpis.map(([t, v, pv, to]: any, i) => {
          let diff = pv && v != null ? ((v - pv) / Math.abs(pv)) * 100 : null;
          return (
            <button
              className={"kpi k" + i}
              key={i}
              onClick={() =>
                go(
                  d.role === "管理层" ? 5 : to,
                  d.role === "管理层"
                    ? "利润表"
                    : ["全部", "支出", "利润表", "100", ""][i],
                )
              }
            >
              <Jewel i={i} />
              <div>
                {t}
                {i !== 4 && <small>（元）</small>}
              </div>
              <b>
                {fmt(v)}
                {i === 4 && v != null ? "%" : ""}
              </b>
              <footer>
                {i === 3 ? "较期初" : "较上月"}{" "}
                {diff == null ? (
                  "—"
                ) : (
                  <span className={diff >= 0 ? "up" : "down"}>
                    {diff >= 0 ? <ArrowUpRight /> : <ArrowDownRight />}
                    {fmt(Math.abs(diff))}%
                  </span>
                )}
              </footer>
            </button>
          );
        })}
      </div>
      <div className="charts">
        <Trend d={d} drill={(x) => (x.length === 7 ? period(x) : go(1, x))} />
        <Donut d={d} jump={(x) => go(2, x || "支出")} />
      </div>
      {d.role !== "管理层" && (
        <>
          <Rail pr={pr} go={() => period(pr.p, 3)} />
          <div className="charts lower">
            <Card
              title={
                <span>
                  凭证待办 <em>{work.length}</em>
                </span>
              }
              tool={
                <button className="text" onClick={() => go(1, "待处理")}>
                  查看全部 <ChevronRight />
                </button>
              }
            >
              {work.slice(0, 5).map((x) => (
                <button className="todo" key={x.id} onClick={() => inspect(x)}>
                  <span className="tile">
                    <FileText />
                  </span>
                  <div>
                    {x.memo}
                    <small>
                      {num(x.n)}　{storeName(d, x.s)}
                    </small>
                  </div>
                  <b>¥ {fmt(x.total)}</b>
                  <Tag>{x.status}</Tag>
                  <ChevronRight />
                </button>
              ))}
              {!work.length && <div className="empty">本期凭证已全部处理</div>}
            </Card>
            <Card
              title="门店利润排行"
              tool={
                <button className="text" onClick={() => go(6)}>
                  全部门店 <ChevronRight />
                </button>
              }
            >
              {top.map((x, i) => (
                <button key={i} className="rank" onClick={() => show(x)}>
                  <span>{i + 1}</span>
                  <div>
                    {x.title}
                    <div>
                      <i
                        style={{
                          width:
                            Math.max(0, (x.profit / top[0].profit) * 100) + "%",
                        }}
                      />
                    </div>
                  </div>
                  <b>{fmt(x.profit)}</b>
                </button>
              ))}
            </Card>
          </div>
        </>
      )}
    </>
  );
}
function Editor({ ctx, seed }: any) {
  const { d, act, msg } = ctx,
    p = d.period.p,
    defaultDate = today.startsWith(p) ? today : p + "-01";
  const [meta, M] = state({
    ...{
      dt: defaultDate,
      memo: "",
      s: d.stores[0]?.id || "",
      source: "手工",
      approval: "",
    },
    ...seed,
    key: crypto.randomUUID(),
  });
  const [lines, L] = state(
    (
      seed?.lines || [
        { code: "1002", amt: 0 },
        { code: "6001", amt: 0 },
      ]
    ).map((x) => ({
      code: x.code,
      dr: +x.amt > 0 ? fmt(x.amt).replaceAll(",", "") : "",
      cr: +x.amt < 0 ? fmt(-x.amt).replaceAll(",", "") : "",
      dim: x.dim || {},
    })),
  );
  const [file, F] = state(null);
  const field = (k, v) => M({ ...meta, [k]: v });
  const cents = (k) =>
    lines.reduce((s, r) => s + Math.round((+r[k] || 0) * 100), 0);
  const diff = cents("dr") - cents("cr");
  const update = (i, x) =>
    L(lines.map((r, j) => (i === j ? { ...r, ...x } : r)));
  async function save(draft) {
    try {
      if (
        diff ||
        !meta.memo.trim() ||
        lines.some((x) => !(+x.dr || +x.cr) || +x.dr < 0 || +x.cr < 0)
      )
        throw Error("请补齐摘要及分录，核对借贷差额");
      await act(
        "write",
        {
          ...meta,
          draft,
          file: file ? await sheetFile(file) : null,
          lines: lines.map((x) => ({
            code: x.code,
            amt: x.dr || "-" + x.cr,
            dim: x.dim,
          })),
        },
        draft ? "草稿已保存" : "已提交审核",
      );
    } catch (e) {
      msg(e.message);
    }
  }
  return (
    <div
      onKeyDown={(e) => {
        if (e.metaKey || e.ctrlKey) {
          if (e.key === "Enter") {
            e.preventDefault();
            save(false);
          }
          if (e.key === "d") {
            e.preventDefault();
            L([...lines, lines.at(-1)]);
          }
        }
      }}
    >
      <div className="fields">
        {[
          ["dt", "凭证日期"],
          ["s", "核算门店"],
          ["source", "凭证来源"],
          ["approval", "审批单号"],
          ["memo", "摘要"],
        ].map(([k, t]) => (
          <label key={k}>
            {t}
            {["s", "source"].includes(k) ? (
              <select
                value={meta[k]}
                onChange={(e) => field(k, e.target.value)}
              >
                {k === "s"
                  ? d.stores.map((x) => (
                      <option key={x.id} value={x.id}>
                        {x.id} · {x.title}
                      </option>
                    ))
                  : ["手工", "审批", "期初", "日结"].map((x) => (
                      <option key={x}>{x}</option>
                    ))}
              </select>
            ) : (
              <input
                value={meta[k]}
                type={k === "dt" ? "date" : "text"}
                placeholder={
                  k === "approval"
                    ? "审批类必填"
                    : k === "dt"
                      ? ""
                      : "填写业务摘要"
                }
                onChange={(e) => field(k, e.target.value)}
              />
            )}
          </label>
        ))}
      </div>
      <div className="row bar">
        <h3>会计分录</h3>
        <button
          className="push text"
          onClick={() =>
            L([...lines, { code: "1002", dr: "", cr: "", dim: {} }])
          }
        >
          <Plus />
          添加分录
        </button>
      </div>
      {lines.map((x, i) => (
        <div key={i} className="entry">
          <div className="row">
            <select
              value={x.code}
              onChange={(e) => update(i, { code: e.target.value })}
            >
              {d.accounts.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.id} {a.title}
                </option>
              ))}
            </select>
            {["dr", "cr"].map((k) => (
              <input
                key={k}
                type="number"
                min="0"
                step=".01"
                value={x[k]}
                placeholder={k === "dr" ? "借方金额" : "贷方金额"}
                onChange={(e) =>
                  update(i, {
                    [k]: e.target.value,
                    [k === "dr" ? "cr" : "dr"]: "",
                  })
                }
              />
            ))}
            <button
              disabled={lines.length === 2}
              onClick={() => L(lines.filter((_, j) => j !== i))}
            >
              <X />
            </button>
          </div>
          <details>
            <summary>辅助核算　{Object.values(x.dim).join(" · ")}</summary>
            <div className="fields">
              {"部门 员工 合伙人 客商 项目 渠道 费用类型"
                .split(" ")
                .map((k) => (
                  <input
                    key={k}
                    placeholder={k}
                    value={x.dim[k] || ""}
                    onChange={(e) =>
                      update(i, { dim: { ...x.dim, [k]: e.target.value } })
                    }
                  />
                ))}
            </div>
          </details>
        </div>
      ))}
      <div className="strip">
        借　{fmt(cents("dr") / 100)}　 贷　{fmt(cents("cr") / 100)}{" "}
        <b className={diff ? "red" : "green"}>差额 {fmt(diff / 100)}</b>
      </div>
      <p>凭证附件 · PDF / PNG / JPG</p>
      <input
        type="file"
        accept=".pdf,.png,.jpg,.jpeg"
        onChange={(e) => F(e.target.files[0])}
      />
      <footer className="actions">
        <button className="btn" onClick={() => save(true)}>
          保存草稿
        </button>
        <button
          disabled={!!diff || !cents("dr")}
          className="primary"
          onClick={() => save(false)}
        >
          提交审核 ⌘ ↵
        </button>
      </footer>
    </div>
  );
}
function Importer({ ctx, compare = false }: any) {
  const [preview, P] = state(null),
    [file, F] = state("");
  async function read(f) {
    P(null);
    try {
      let file = await sheetFile(f);
      F(file);
      P(await ctx.api(compare ? "compare" : "preview", { file }));
    } catch (e) {
      ctx.msg(e.message);
    }
  }
  if (compare)
    return (
      <>
        <p>
          使用「导出报表」获取四表模板。保留表头，将独立核算值填回对应工作表上传。按门店编码、科目和合伙人匹配，金额比较到分。
        </p>
        <input
          type="file"
          accept=".xlsx"
          onChange={(e) => read(e.target.files[0])}
        />
        {preview && (
          <>
            <div className="strip">
              已核对 {preview.count} 个字段　
              <b className={preview.diff ? "red" : "green"}>
                {preview.diff} 处差异
              </b>
            </div>
            {preview.diff > 0 && (
              <Table
                cols={["表名", "业务键", "字段", "系统值", "文件值"]}
                rows={preview.errors}
              />
            )}
            {preview.diff > 500 && <small>仅展示前 500 处</small>}
          </>
        )}
      </>
    );
  return (
    <>
      <p>
        按模板填写，每行一张借贷凭证。外部单号在账套内唯一。审批类请填写审批号。
      </p>
      <button className="btn" onClick={() => ctx.download("template")}>
        <Download />
        下载 Excel 模板
      </button>
      <p>
        <input
          type="file"
          accept=".xlsx"
          onChange={(e) => read(e.target.files[0])}
        />
      </p>
      {preview && (
        <>
          <div className="strip">
            共 {preview.count} 行　合计 ¥ {fmt(preview.total)}
          </div>
          {preview.errors.map((x, i) => (
            <p className="red" key={i}>
              {x}
            </p>
          ))}
          <button
            className="primary"
            disabled={!!preview.errors.length || !preview.count}
            onClick={() => ctx.act("import", { file }, "已导入待审核凭证")}
          >
            确认整批导入
          </button>
        </>
      )}
    </>
  );
}
function Form({ m, ctx }: any) {
  const { d, act } = ctx;
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        let data = Object.fromEntries(new FormData(e.currentTarget)) as any;
        m.fields.forEach(([k, , type]: any) => {
          if (type === "bool") data[k] = data[k] === "true";
        });
        act(m.op, { ...m.extra, ...data }, "已保存");
      }}
    >
      {m.hint && <p>{m.hint}</p>}
      <div className="fields">
        {m.fields.map(([k, t, type = "text", v = ""]: any) => (
          <label key={k}>
            {t}
            {k === "s" && type === "store" ? (
              <select name="s" required>
                {d.stores.map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.id} {x.title}
                  </option>
                ))}
              </select>
            ) : k === "card" && type === "card" ? (
              <select name="card" required>
                {(d.members || []).map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.id} · {x.card_no} · {x.s}
                  </option>
                ))}
              </select>
            ) : k === "employee_id" && type === "employee" ? (
              <select name="employee_id" required>
                {(d.employees || [])
                  .filter((x: any) => x.status === "在职")
                  .map((x: any) => (
                    <option key={x.id} value={x.id}>
                      {x.name} · {x.code} · {x.s} · 职级{x.grade}
                    </option>
                  ))}
              </select>
            ) : type === "bool" ? (
              <select name={k} required defaultValue={String(v || "true")}>
                <option value="true">是</option>
                <option value="false">否</option>
              </select>
            ) : (
              <input
                type={type}
                name={k}
                required
                defaultValue={v}
                step={type === "number" ? ".01" : undefined}
                min={type === "number" ? 0 : undefined}
              />
            )}
          </label>
        ))}
      </div>
      <footer className="actions">
        <button className="primary">确认保存</button>
      </footer>
    </form>
  );
}
function Reports({ ctx }: any) {
  const { d, go, tab, T } = ctx,
    a = d.summary,
    acc = d.accounts;
  const items = ["利润表", "资产负债表", "现金流量表", "权益变动表"];
  const cat = (k) =>
    acc
      .filter((x) => x.kind === k)
      .map((x) => [
        x.id,
        x.title,
        (k === "收入" ? -1 : 1) * (x.dr - x.cr),
        x.id,
      ]);
  let cash = acc.filter((x) => ["1001", "1002"].includes(x.id)),
    startEquity =
      a.equity -
      a.profit -
      sum(
        acc.filter((x) => x.kind === "权益"),
        "cr",
      ) +
      sum(
        acc.filter((x) => x.kind === "权益"),
        "dr",
      );
  const data = [
    [
      ...cat("收入"),
      ["", "营业收入合计", +a.income],
      ...cat("支出"),
      ["", "支出合计", +a.cost],
      ["", "净利润", +a.profit],
    ],
    [
      ...acc
        .filter((x) => ["资产", "负债", "权益"].includes(x.kind))
        .map((x) => [
          x.id,
          x.title,
          (x.kind === "资产" ? 1 : -1) * x.balance,
          x.id,
        ]),
      [
        "",
        "累计未结转损益",
        +a.equity +
          sum(
            acc.filter((x) => x.kind === "权益"),
            "balance",
          ),
      ],
      ["", "资产合计", +a.assets],
      ["", "负债与权益合计", +a.debt + +a.equity],
    ],
    [
      ["", "期初现金", +a.start],
      ["", "现金借方发生额", sum(cash, "dr")],
      ["", "现金贷方发生额", sum(cash, "cr")],
      ["", "净增加额", a.cash - a.start],
      ["", "期末现金", +a.cash],
    ],
    [
      ["", "期初权益", startEquity],
      ["", "本期净利润", +a.profit],
      ["", "其他权益变动", a.equity - a.profit - startEquity],
      ["", "期末权益", +a.equity],
    ],
  ];
  let i = Math.max(0, items.indexOf(tab));
  return (
    <Card
      title="财务报表 · 试算"
      tool={
        <button className="btn" onClick={() => window.print()}>
          <Printer />
          打印 / PDF
        </button>
      }
    >
      <Tabs v={items[i]} set={T} items={items} />
      <div className="strip">
        {d.period.p}　人民币 · 元　
        {
          [
            "收入贷方净额 − 支出借方净额",
            "资产 = 负债 + 权益（含累计损益）",
            "现金及银行存款净变动简表，含账户间划转",
            "期初权益 + 本期净利 + 其他权益变动",
          ][i]
        }{" "}
        <Tag>平衡</Tag>
      </div>
      <Table
        search={false}
        limit={50}
        cols={["科目编码", "报表项目", "金额（元）"]}
        rows={data[i]}
        on={
          d.role === "管理层" ? null : (x) => typeof x === "string" && go(2, x)
        }
      />
    </Card>
  );
}
function Audit({ ctx }: any) {
  const [a, A] = state<any>(null);
  const [q, Q] = state("");
  const [qInput, QI] = state("");
  const [page, Pg] = state(0);
  const PAGE = 100;
  const load = async (query: string, pageNo: number) => {
    try {
      const r = await ctx.api("audit_search", { q: query, limit: PAGE, offset: pageNo * PAGE });
      A(r);
    } catch (e: any) {
      ctx.msg(e.message);
    }
  };
  effect(() => {
    load(q, 0);
  }, [ctx.d]);
  if (!a) return <p>正在验证审计链…</p>;
  const exportCsv = async () => {
    try {
      const r = await ctx.api("audit_search", { q, limit: 5000, offset: 0 });
      const esc = (v: any) => '"' + String(v == null ? "" : v).replace(/"/g, '""') + '"';
      const csv =
        "\ufeff时间,操作人,操作,详情,指纹\n" +
        r.rows.map((x: any) => [x.ts, x.actor, x.action, x.detail, x.digest].map(esc).join(",")).join("\n");
      const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const el = document.createElement("a");
      el.href = url;
      el.download = "audit-" + new Date().toISOString().slice(0, 10) + ".csv";
      el.click();
      URL.revokeObjectURL(url);
      ctx.msg("已导出 " + r.rows.length + " 条");
    } catch (e: any) {
      ctx.msg(e.message);
    }
  };
  const total = a.total || 0;
  const pages = Math.max(1, Math.ceil(total / PAGE));
  return (
    <>
      <div className="strip">
        <ShieldCheck />
        审计链校验通过 · {a.head.slice(0, 18)}　共 {total} 条 · 第 {page + 1}/{pages} 页
      </div>
      <form className="row" onSubmit={(e) => {
        e.preventDefault();
        Q(qInput);
        Pg(0);
        load(qInput, 0);
      }}>
        <input value={qInput} onChange={(e) => QI(e.target.value)} placeholder="搜索操作人 / 操作 / 详情 / 时间" style={{ width: 260 }} />
        <button className="btn">搜索</button>
        <button type="button" className="btn" onClick={exportCsv}>导出当前筛选 CSV</button>
        {q && <button type="button" className="btn" onClick={() => { Q(""); QI(""); Pg(0); load("", 0); }}>清除</button>}
      </form>
      <Table
        search={false}
        limit={100}
        cols={["时间", "操作人", "操作", "详情", "指纹"]}
        rows={a.rows.map((x: any) => [
          (x.ts || "").slice(0, 19).replace("T", " "),
          x.actor,
          x.action,
          x.detail,
          (x.digest || "").slice(0, 12),
        ])}
      />
      <div className="row bar">
        <small className="push">导出上限 5000 条；审计链校验通过。</small>
        <button className="btn" disabled={page <= 0} onClick={() => { const n = page - 1; Pg(n); load(q, n); }}>上一页</button>
        <button className="btn" disabled={page + 1 >= pages} onClick={() => { const n = page + 1; Pg(n); load(q, n); }}>下一页</button>
      </div>
    </>
  );
}
function Module({ ctx }: any) {
  const {
    d,
    page,
    go,
    tab,
    T,
    inspect,
    edit,
    form,
    confirm,
    act,
    show,
    download,
    open,
  } = ctx;
  const p = d.period.p,
    pr = d.period,
    k = pr.step,
    a = d.summary,
    u = d.role,
    able = u === "制单" && !d.frozen && !pr.closed,
    review = u === "审核" && !d.frozen && !pr.closed;
  const ss = ["s", "核算门店", "store"];
  const fieldBtn = (label, fn) => (
    <button className="btn" onClick={fn}>
      <Plus />
      {label}
    </button>
  );
  if (page === 1) {
    let statuses = [
        "全部",
        "待处理",
        "草稿",
        "待审核",
        "待过账",
        "已过账",
        "已作废",
      ],
      f = statuses.includes(tab) ? tab : "全部";
    const vs = d.vouchers.filter(
      (x) =>
        f === "全部" ||
        (f === "待处理"
          ? !["已过账", "已作废"].includes(x.status)
          : x.status === f),
    );
    return (
      <Card
        title="凭证列表"
        tool={
          able && (
            <button
              className="btn"
              onClick={() => open({ type: "import", title: "导入凭证" })}
            >
              <Upload />
              导入凭证
            </button>
          )
        }
      >
        <Tabs items={statuses} v={f} set={T} />
        <Table
          key={tab}
          initial={statuses.includes(tab) ? "" : tab}
          on={inspect}
          cols={[
            "凭证号",
            "业务日期",
            "摘要",
            "核算门店",
            "借贷金额（元）",
            "制单人",
            "状态",
            "",
          ]}
          rows={vs.map((x) => [
            num(x.n),
            x.dt,
            x.memo,
            x.s + " " + storeName(d, x.s),
            +x.total,
            x.maker,
            <Tag>{x.status}</Tag>,
            <ChevronRight />,
            x,
          ])}
        />
      </Card>
    );
  }
  if (page === 2)
    return (
      <Card
        title={tab === "100" ? "现金及银行存款" : "科目余额表"}
        tool={
          <div className="row">
            {tab && (
              <button className="text" onClick={() => T("")}>
                全部科目
              </button>
            )}
            <Tag>平衡</Tag>
          </div>
        }
      >
        <Table
          initial={tab === "100" ? "" : tab}
          key={tab}
          cols={[
            "科目编码",
            "科目名称",
            "类别",
            "期初净借",
            "本期借方",
            "本期贷方",
            "期末净借",
            "",
          ]}
          rows={d.accounts
            .filter((x) => tab !== "100" || ["1001", "1002"].includes(x.id))
            .map((x) => [
              x.id,
              x.title,
              x.kind,
              +x.opening,
              +x.dr,
              +x.cr,
              +x.balance,
              <ChevronRight />,
              x,
            ])}
          on={(x) =>
            open({ type: "account", title: x.id + " · " + x.title, x })
          }
        />
      </Card>
    );
  if (page === 3) {
    const missing = d.stores.filter((x) => !x.qty),
      pending = d.vouchers.filter(
        (x) => !["已过账", "已作废"].includes(x.status),
      ),
      op = pr.closed
        ? "reopen"
        : k === 6
          ? "generate"
          : k === 15
            ? "close"
            : "next";
    const title = pr.closed
      ? pr.reopen
        ? "复核反结账"
        : "申请反结账"
      : k === 6
        ? "一键生成四表"
        : k === 15
          ? "锁定期间"
          : "确认「" + steps[k] + "」";
    const who = op === "close" || pr.reopen ? "过账" : "审核";
    return (
      <>
        <Rail
          pr={pr}
          go={() =>
            document
              .getElementById("node")
              ?.scrollIntoView({ behavior: "smooth" })
          }
        />
        <Card
          title={
            pr.closed ? "已关账" : d.frozen ? "经营数据已锁定" : "核算期间开放"
          }
          tool={
            <div className="row">
              <button
                className="btn"
                disabled={u === "审计"}
                onClick={() =>
                  open({ type: "compare", title: "月结四表 · 差异核对" })
                }
              >
                <Upload />
                四表对拍
              </button>
              {d.batch && (
                <button className="btn" onClick={() => download("four")}>
                  <Download />
                  月结四表
                </button>
              )}
              <button
                className="btn"
                onClick={() => form("月结备注", "note", [["note", "补充说明"]])}
              >
                备注
              </button>
              <button
                className="primary"
                disabled={who !== u}
                onClick={() => {
                  if (op === "reopen") {
                    confirm(
                      title,
                      op,
                      { step: k },
                      "确认定稿后本期经营数据不可回改。",
                    );
                    return;
                  }
                  const fields =
                    k === 5
                      ? [
                          ["evidence", "节点证据（说明/文件名）"],
                          ["store_sign_name", "门店确认人"],
                          ["supervisor_sign_name", "督导确认人"],
                        ]
                      : [["evidence", "节点证据（说明/文件名）"]];
                  form(
                    title,
                    op,
                    fields,
                    { step: k },
                    k === 6
                      ? "系统将先做四表勾稽，差≠0 禁止生成；生成后记入节点证据。"
                      : k === 5
                        ? "6 号定稿需门店、督导双签；证据指纹随节点留存。"
                        : "无证据不得推进节点；原因码与证据指纹写入台账。",
                  );
                }}
              >
                {who !== u ? who + "岗 · " : ""}
                {title}
              </button>
            </div>
          }
        >
          <div className="strip">
            次月 7 日零时锁定　{d.deadline}　
            {d.batch
              ? "批次 V1 · " + d.batch.digest.slice(0, 12)
              : "未生成四表"}
          </div>
          <div className="row bar">
            <button className="text" onClick={() => go(6, "缺报")}>
              缺报 {missing.length} 家
            </button>
            <button className="text" onClick={() => go(1, "待处理")}>
              凭证待办 {pending.length} 笔
            </button>
            <button className="text" onClick={() => go(4, "待核对")}>
              分润核对 <ArrowRight />
            </button>
          </div>
          <div id="node">
            <Table
              search={false}
              cols={[
                "节点",
                "次月截止",
                "责任岗",
                "状态",
                "证据 / 原因码",
                "双签 / 确认",
              ]}
              rows={steps.map((x, i) => {
                let e = d.events.find((t) => t.detail === p + " " + (i + 1));
                const n = (d.nodes || []).find((t) => t.step === i + 1);
                const signs = (n?.confirms || [])
                  .map((s) => s.signer_role + ":" + s.signer_name)
                  .join(" / ");
                return [
                  String(i + 1).padStart(2, "0") + "　" + x,
                  days[i] + " 日",
                  n?.owner || ["招商部", "图书部", "门店", "督导"][i] || "财务部",
                  <Tag>{k > i ? "已完成" : k === i ? "待确认" : "未开始"}</Tag>,
                  (n?.evidence || "—") +
                    (n?.evidence_sha && n.evidence_sha !== "-"
                      ? " · " + n.evidence_sha.slice(0, 12)
                      : ""),
                  signs || e?.actor || (i < k ? "样例导入" : "—"),
                ];
              })}
            />
          </div>
        </Card>
      </>
    );
  }
  if (page === 4) {
    let rows = d.shares.map((x) => {
      let t = d.receipts.find((t) => t.s === x.s && t.partner === x.partner);
      return {
        ...x,
        t,
        status: t ? (+t.paid === +x.due ? "相符" : "差异") : "待核对",
      };
    });
    let filters = ["全部", "待核对", "差异", "相符"],
      v = filters.includes(tab) ? tab : "全部";
    return (
      <Card
        title="门店分润转账明细"
        tool={
          review &&
          form &&
          fieldBtn("添加分润规则", () =>
            form("添加分润规则", "contract", [
              ss,
              ["partner", "合伙人编号"],
              ["rate", "比例（%）", "number"],
              ["floor_amt", "保底金额", "number", 0],
              ["threshold", "阶梯起点", "number", 0],
              ["extra", "超额增量（%）", "number", 0],
            ]),
          )
        }
      >
        <div className="strip">
          应转合计 ¥ {fmt(a.due)}　已录回单 {d.receipts.length} / {rows.length}
          　
          {d.batch
            ? "已定稿 · " + d.batch.digest.slice(0, 12)
            : "试算 · 未定稿"}
        </div>
        <Tabs items={filters} v={v} set={T} />
        <Table
          key={v}
          cols={[
            "门店",
            "合伙人",
            "利润",
            "比例 %",
            "保底金额",
            "应转金额",
            "实转金额",
            "状态",
          ]}
          rows={rows
            .filter((x) => v === "全部" || x.status === v)
            .map((x) => [
              x.s + " " + storeName(d, x.s),
              x.partner,
              +x.profit,
              +x.rate,
              +x.floor_amt,
              +x.due,
              x.t ? +x.t.paid : null,
              <Tag>{x.status}</Tag>,
              x,
            ])}
          on={(x) => open({ type: "share", title: "分润核对 · " + x.s, x })}
        />
      </Card>
    );
  }
  if (page === 5) return <Reports ctx={ctx} />;
  if (page === 6) {
    let filters = [
        "全部",
        "老店",
        "亏损",
        "缺报",
        ...new Set<string>(d.stores.map((x) => x.area)),
      ],
      v = filters.includes(tab) ? tab : "全部";
    return (
      <Card
        title={"门店损益 · " + d.stores.length + " 家"}
        tool={
          review &&
          fieldBtn("新增门店", () =>
            form("新增门店", "store", [
              ["s", "编码（MF 加数字）"],
              ["title", "门店名称"],
              ["area", "督导组"],
              ["opened", "开业日期", "date", p + "-01"],
            ]),
          )
        }
      >
        <Table
          key={tab}
          initial={filters.includes(tab) ? "" : tab}
          tools={
            <select value={v} onChange={(e) => T(e.target.value)}>
              {filters.map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
          }
          cols={[
            "门店编码",
            "门店名称",
            "督导组",
            "收入",
            "支出",
            "净利润",
            "利润率",
            "状态",
          ]}
          rows={d.stores
            .filter(
              (x) =>
                v === "全部" ||
                (v === "老店"
                  ? x.old
                  : v === "亏损"
                    ? x.profit < 0
                    : v === "缺报"
                      ? !x.qty
                      : x.area === v),
            )
            .map((x) => [
              x.id,
              x.title,
              x.area,
              +x.income,
              +x.cost,
              +x.profit,
              +x.income ? fmt((100 * x.profit) / x.income) + "%" : "—",
              <Tag>{x.qty ? "已过账" : "缺报"}</Tag>,
              x,
            ])}
          on={show}
        />
      </Card>
    );
  }
  if (page === 7)
    return (
      <Card
        title="月度支出预算"
        tool={
          review &&
          fieldBtn("设定本期预算", () =>
            form("设定支出预算", "budget", [
              ["amt", "金额（元）", "number", +pr.budget],
            ]),
          )
        }
      >
        <div className="strip">
          预算总额 ¥ {fmt(pr.budget)}　已支出 ¥ {fmt(a.cost)}　审批占用 ¥{" "}
          {fmt(d.reserved)}　可用 ¥ {fmt(pr.budget - a.cost - d.reserved)}
        </div>
        <Table
          search={false}
          cols={[
            "会计期间",
            "支出预算",
            "已发生支出",
            "预算余额",
            "执行进度",
            "执行率",
          ]}
          rows={d.periods.map((x) => {
            let spent = sum(
              d.trend.filter((t) => t.dt.startsWith(x.p)),
              "cost",
            );
            return [
              x.p,
              +x.budget,
              spent,
              x.budget - spent,
              <progress value={spent} max={+x.budget || 1} />,
              +x.budget ? fmt((100 * spent) / x.budget) + "%" : "—",
            ];
          })}
        />
      </Card>
    );
  if (page === 8) {
    let filters = ["审批", "发票", "资产", "工资"],
      v = filters.includes(tab) ? tab : "审批",
      label = {
        审批: "扣减",
        发票: "其中税额",
        资产: "预计残值",
        工资: "代扣",
      }[v];
    return (
      <Card
        title="事项台账"
        tool={
          able &&
          fieldBtn("登记" + v, () =>
            form(
              "登记" + v,
              "item",
              [
                ss,
                ["num", "业务编号"],
                ["title", "说明"],
                ["amt", "金额", "number"],
                ["deduction", label, "number", 0],
              ],
              { category: v },
            ),
          )
        }
      >
        <Tabs items={filters} v={v} set={T} />
        <Table
          key={v}
          cols={[
            "业务编号",
            "说明",
            "门店",
            "金额",
            label,
            v === "工资" ? "实发工资" : "扣除后金额",
            "凭证",
          ]}
          rows={d.items
            .filter((x) => x.category === v)
            .map((x) => [
              x.num,
              x.title,
              x.s,
              +x.amt,
              +x.deduction,
              x.amt - x.deduction,
              x.linked ? (
                <button
                  className="text"
                  onClick={() =>
                    inspect(d.vouchers.find((t) => t.id === x.linked))
                  }
                >
                  已关联
                </button>
              ) : able && ["审批", "工资"].includes(v) ? (
                <button
                  className="text"
                  onClick={() =>
                    edit({
                      memo: x.title,
                      s: x.s,
                      source: "审批",
                      approval: x.num,
                      lines:
                        v === "工资"
                          ? [
                              { code: "6402", amt: x.amt },
                              { code: "2211", amt: x.deduction - x.amt },
                              { code: "2221", amt: -x.deduction },
                            ].filter((t) => +t.amt)
                          : [
                              { code: "6602", amt: x.amt },
                              { code: "2202", amt: -x.amt },
                            ],
                    })
                  }
                >
                  转凭证
                </button>
              ) : (
                "—"
              ),
            ])}
        />
      </Card>
    );
  }
  if (page === 9) return <InvoicePage ctx={ctx} />;
  if (page === 10) return <AssetsPage ctx={ctx} />;
  if (page === 11) return <PayrollsPage ctx={ctx} />;
  if (page === 13) return <QualityPage ctx={ctx} />;
  if (page === 14) return <DataPage ctx={ctx} />;
  if (page === 15) return <MembersPage ctx={ctx} />;
  if (page === 16) return <BankPage ctx={ctx} />;
  if (page === 17) return <OpeningPage ctx={ctx} />;
  if (page === 18) return <IntegrationPage ctx={ctx} />;
  return <SettingsPage ctx={ctx} />;
}
function SettingsPage({ ctx }: any) {
  const [s, setS] = state<any>(null);
  const [tab, setTab] = state("账号管理");
  const [edit, setEdit] = state<any>(null);
  const [resetTo, setResetTo] = state<any>(null);
  const [sessions, setSessions] = state<any>(null);
  const [health, setHealth] = state<any>(null);
  const [busy, setBusy] = state(false);
  const [err, setErr] = state("");
  const reload = async () => {
    try {
      const r = await ctx.api("settings");
      setS(r);
      setErr("");
      if (r.settings?.org_name)
        document.title = `${r.settings.org_name} · 财务管理工作台`;
    } catch (e: any) {
      setErr(e.message);
    }
  };
  effect(() => {
    reload();
  }, [ctx.d]);
  const loadSessions = async () => {
    try {
      const r = await ctx.api("session_list");
      setSessions(r);
    } catch (e: any) {
      ctx.msg(e.message);
    }
  };
  effect(() => {
    if (tab === "会话管理") loadSessions();
  }, [tab, ctx.d]);
  const loadHealth = async () => {
    try {
      const r = await ctx.api("health");
      setHealth(r);
    } catch (e: any) {
      ctx.msg(e.message);
    }
  };
  effect(() => {
    if (tab === "运行状态") loadHealth();
  }, [tab, ctx.d]);
  if (!s) return <Card title="系统设置"><p>{err || "正在加载系统设置…"}</p></Card>;
  const v = tab;
  const run = async (op: string, b: any, ok: string) => {
    if (busy) return false;
    setBusy(true);
    try {
      await ctx.api(op, b);
      ctx.msg(ok);
      await reload();
      return true;
    } catch (e: any) {
      ctx.msg(e.message);
      return false;
    } finally {
      setBusy(false);
    }
  };
  const sizeText = (n: number) =>
    n > 1024 * 1024 ? (n / 1024 / 1024).toFixed(1) + " MB" : Math.ceil(n / 1024) + " KB";
  const tabs = ["账号管理", "密码安全", "会话管理", "系统参数", "账套与权限", "口径注册表", "审计日志", "运行状态"];
  return (
    <Card title="系统设置">
      <div className="strip">
        <Settings />
        当前登录：{s.current} · {ctx.d.role} · {s.version}
        <span className="push">仅管理员账号可进入此页</span>
      </div>
      <Tabs items={tabs} v={v} set={setTab} />
      {v === "账号管理" && (
        <>
          <div className="row bar">
            <small className="push">共 {s.accounts.length} 个账号 · 只保留账号名，不保存明文密码</small>
            <button className="btn" onClick={() => setEdit({ _new: true, username: "", name: "", role: "制单", is_admin: false, active: true, data_scope: "all", stores: [] })}>
              <Plus /> 新增账号
            </button>
          </div>
          {edit && (
            <form
              key={"edit-" + (edit.username || "new")}
              onSubmit={async (e) => {
                e.preventDefault();
                const f = new FormData(e.currentTarget);
                const payload: any = {
                  username: edit._new ? String(f.get("username") || "").trim() : edit.username,
                  name: String(f.get("name") || "").trim(),
                  role: String(f.get("role") || ""),
                  is_admin: f.get("is_admin") === "true",
                  active: edit._new ? true : f.get("active") === "true",
                  data_scope: String(f.get("data_scope") || "all"),
                  stores: String(f.get("stores") || "").trim(),
                };
                if (edit._new) payload.password = String(f.get("password") || "");
                const ok = await run(
                  edit._new ? "account_add" : "account_update",
                  payload,
                  edit._new ? "账号已创建" : "账号已更新",
                );
                if (ok) setEdit(null);
              }}
            >
              <div className="fields">
                {edit._new && (
                  <label>登录账号
                    <input name="username" placeholder="字母开头，3–32 位" autoComplete="off" required />
                  </label>
                )}
                <label>姓名 / 备注
                  <input name="name" defaultValue={edit.name || ""} placeholder="如：财务部·张三" required />
                </label>
                <label>岗位
                  <select name="role" defaultValue={edit.role || "制单"} disabled={!edit._new && edit.username === s.current} required>
                    {s.roles.map((x: string) => <option key={x}>{x}</option>)}
                  </select>
                </label>
                {edit._new && (
                  <label>初始密码
                    <input name="password" type="password" autoComplete="new-password" placeholder={"至少 " + s.settings.password_min_length + " 位，含字母和数字"} required />
                  </label>
                )}
                <label>账号状态
                  <select name="active" defaultValue={edit._new ? "true" : String(edit.active)} disabled={!edit._new && edit.username === s.current}>
                    <option value="true">启用</option>
                    <option value="false">停用</option>
                  </select>
                </label>
                <label>管理员权限
                  <select name="is_admin" defaultValue={String(edit.is_admin)} disabled={!edit._new && edit.username === s.current}>
                    <option value="false">普通账号</option>
                    <option value="true">系统管理员</option>
                  </select>
                </label>
                <label>数据范围
                  <select name="data_scope" defaultValue={edit.data_scope || "all"}>
                    <option value="all">全部门店</option>
                    <option value="custom">指定门店</option>
                  </select>
                </label>
                <label>允许门店编码
                  <input name="stores" defaultValue={(edit.stores || []).join(",")} placeholder="MF001,MF002（仅指定门店时填写）" />
                </label>
              </div>
              <footer className="actions">
                <button type="button" className="btn" onClick={() => setEdit(null)}>取消</button>
                <button className="primary" disabled={busy}>{edit._new ? "创建账号" : "保存账号"}</button>
              </footer>
            </form>
          )}
          {resetTo && (
            <form
              className="row"
              onSubmit={async (e) => {
                e.preventDefault();
                const f = new FormData(e.currentTarget);
                const ok = await run("account_reset", { username: resetTo.username, password: String(f.get("password") || "") }, "密码已重置");
                if (ok) setResetTo(null);
              }}
            >
              <b>重置 {resetTo.username} 的密码</b>
              <input name="password" type="password" autoComplete="new-password" placeholder={"新密码，至少 " + s.settings.password_min_length + " 位"} required style={{ width: 220 }} />
              <button className="primary" disabled={busy}>确认重置</button>
              <button type="button" className="btn" onClick={() => setResetTo(null)}>取消</button>
            </form>
          )}
          <Table
            search={false}
            cols={["账号", "姓名 / 备注", "岗位", "管理员", "数据范围", "状态", "密码状态", "最近登录", "操作"]}
            rows={s.accounts.map((a: any) => [
              a.username,
              a.name,
              a.role,
              a.is_admin ? "是" : "否",
              a.data_scope === "custom" ? `指定 ${ (a.stores || []).length } 店` : "全部门店",
              a.active ? "启用" : "停用",
              a.password_expired ? "已过期" : a.password_changed_at ? "正常" : "未记录",
              a.last_login ? a.last_login.replace("T", " ").slice(0, 16) : "—",
              <span className="row" key={a.username}>
                <button className="btn" onClick={() => setEdit({ ...a, _new: false })}>编辑</button>
                <button className="btn" onClick={() => setResetTo(a)}>重置密码</button>
                {a.username !== s.current && (
                  <button className="btn" disabled={busy} onClick={() => run("account_update", { username: a.username, active: !a.active }, a.active ? "账号已停用" : "账号已启用")}>
                    {a.active ? "停用" : "启用"}
                  </button>
                )}
              </span>,
            ])}
          />
          <p><small>说明：停用账号会立即禁止登录，但不会删除其历史操作记录；系统至少保留一个启用的管理员账号。</small></p>
        </>
      )}
      {v === "密码安全" && (
        <>
          <Card title="修改我的密码">
            <form
              key={"pwd-" + s.current}
              onSubmit={async (e) => {
                e.preventDefault();
                const f = new FormData(e.currentTarget);
                const np = String(f.get("new_password") || "");
                const cp = String(f.get("confirm_password") || "");
                if (np !== cp) return ctx.msg("两次输入的新密码不一致");
                const ok = await run("account_password", { old_password: String(f.get("old_password") || ""), new_password: np }, "密码已修改");
                if (ok) (e.currentTarget as HTMLFormElement).reset();
              }}
            >
              <div className="fields">
                <label>原密码<input name="old_password" type="password" autoComplete="current-password" required /></label>
                <label>新密码<input name="new_password" type="password" autoComplete="new-password" placeholder={"至少 " + s.settings.password_min_length + " 位"} required /></label>
                <label>确认新密码<input name="confirm_password" type="password" autoComplete="new-password" required /></label>
              </div>
              <footer className="actions"><button className="primary" disabled={busy}>修改密码</button></footer>
            </form>
          </Card>
          <Card title="密码与登录策略">
            <form
              key={"policy-" + JSON.stringify(s.settings)}
              onSubmit={async (e) => {
                e.preventDefault();
                const f = new FormData(e.currentTarget);
                await run("settings_save", {
                  password_min_length: Number(f.get("password_min_length")),
                  password_need_letter_digit: f.get("password_need_letter_digit") === "true",
                  login_max_fail: Number(f.get("login_max_fail")),
                  lock_minutes: Number(f.get("lock_minutes")),
                  session_timeout: Number(f.get("session_timeout")),
                  password_expire_days: Number(f.get("password_expire_days")),
                  password_history: Number(f.get("password_history")),
                }, "安全策略已保存");
              }}
            >
              <div className="fields">
                <label>密码最小长度（8–32 位）
                  <input name="password_min_length" type="number" min={8} max={32} defaultValue={s.settings.password_min_length} required />
                </label>
                <label>登录失败上限（3–10 次）
                  <input name="login_max_fail" type="number" min={3} max={10} defaultValue={s.settings.login_max_fail} required />
                </label>
                <label>锁定时长（1–60 分钟）
                  <input name="lock_minutes" type="number" min={1} max={60} defaultValue={s.settings.lock_minutes} required />
                </label>
                <label>会话超时（5–240 分钟）
                  <input name="session_timeout" type="number" min={5} max={240} defaultValue={s.settings.session_timeout} required />
                </label>
                <label>密码有效期（天，0=不过期）
                  <input name="password_expire_days" type="number" min={0} max={3650} defaultValue={s.settings.password_expire_days} required />
                </label>
                <label>禁止重复使用历史密码（最近 N 次，0=不限制）
                  <input name="password_history" type="number" min={0} max={10} defaultValue={s.settings.password_history} required />
                </label>
                <label>新密码必须同时包含字母和数字
                  <select name="password_need_letter_digit" defaultValue={String(s.settings.password_need_letter_digit)}>
                    <option value="true">是</option>
                    <option value="false">否</option>
                  </select>
                </label>
              </div>
              <footer className="actions"><button className="primary" disabled={busy}>保存安全策略</button></footer>
            </form>
          </Card>
        </>
      )}
      {v === "会话管理" && (
        <>
          <div className="row bar">
            <small className="push">
              当前有效会话 · 会话超时 {s.settings.session_timeout} 分钟 · 仅管理员可见
            </small>
            <button className="btn" onClick={loadSessions}>刷新</button>
          </div>
          {!sessions ? (
            <p>正在加载会话…</p>
          ) : (
            <Table
              search={false}
              limit={50}
              cols={["账号", "岗位", "登录 IP", "登录时间", "最近活动", "当前", "操作"]}
              rows={sessions.rows.map((x: any) => [
                x.account || "—",
                x.actor,
                x.ip || "—",
                x.created ? x.created.slice(0, 19).replace("T", " ") : "—",
                x.touched ? x.touched.slice(0, 19).replace("T", " ") : "—",
                x.current ? "当前" : "",
                x.current ? (
                  "—"
                ) : (
                  <button
                    className="btn"
                    disabled={busy}
                    onClick={async () => {
                      if (await run("session_revoke", { sid: x.sid }, "已强制下线"))
                        loadSessions();
                    }}
                  >
                    强制下线
                  </button>
                ),
              ])}
            />
          )}
          <p><small>说明：强制下线会立即删除该登录态，对应用户需要重新登录；不会删除其历史操作记录，也不能在当前会话中下线自己。</small></p>
        </>
      )}
      {v === "系统参数" && (
        <>
          <Card title="基础信息与默认账套">
            <form
              key={"sys-" + JSON.stringify(s.settings)}
              onSubmit={async (e) => {
                e.preventDefault();
                const f = new FormData(e.currentTarget);
                await run("settings_save", {
                  org_name: String(f.get("org_name") || ""),
                  default_book: Number(f.get("default_book") || 0),
                  auto_backup: f.get("auto_backup") === "true",
                  backup_hour: Number(f.get("backup_hour") || 2),
                  offsite_dir: String(f.get("offsite_dir") || "").trim(),
                }, "系统参数已保存");
              }}
            >
              <div className="fields">
                <label>机构 / 品牌名称
                  <input name="org_name" defaultValue={s.settings.org_name} maxLength={40} required />
                </label>
                <label>登录后默认账套
                  <select name="default_book" defaultValue={String(s.settings.default_book || 0)}>
                    <option value="0">最新账套</option>
                    {s.books.map((b: any) => <option key={b.id} value={b.id}>#{b.id} {b.title}</option>)}
                  </select>
                </label>
                <label>每日自动备份
                  <select name="auto_backup" defaultValue={String(s.settings.auto_backup)}>
                    <option value="true">开启（每天 {s.settings.backup_hour}:00 后）</option>
                    <option value="false">关闭</option>
                  </select>
                </label>
                <label>自动备份小时（0–23）
                  <input name="backup_hour" type="number" min={0} max={23} defaultValue={s.settings.backup_hour} required />
                </label>
                <label>异地备份目录（可选）
                  <input name="offsite_dir" defaultValue={s.settings.offsite_dir || ""} placeholder="/Volumes/NAS/财务备份（绝对路径）" />
                </label>
              </div>
              <footer className="actions"><button className="primary" disabled={busy}>保存系统参数</button></footer>
            </form>
          </Card>
          <Card title="数据备份" tool={<div className="row"><button className="btn" disabled={busy} onClick={() => run("backup", {}, "备份已生成")}>立即备份</button><button className="btn" disabled={busy} onClick={() => run("restore_drill", {}, "恢复演练通过")}>恢复演练</button></div>}>
            <p><small>备份文件保存在本机数据目录 backups/ 下，采用 pg_dump 自定义格式；自动备份每日执行一次，不自动删除旧备份；配置异地备份目录后每次备份自动复制一份；恢复演练会在临时数据库实际恢复并校验凭证数，不触碰生产库。</small></p>
            <Table
              search={false}
              limit={5}
              cols={["备份文件", "大小", "生成时间"]}
              rows={s.backups.map((b: any) => [b.name, sizeText(b.size), b.mtime])}
            />
          </Card>
          <Card title="关于系统">
            <div className="strip">
              <b>Astraea Finance</b> {s.version}
              <span className="push">Astraea Finance · 开源版</span>
            </div>
            <p><small>本地 PostgreSQL 账套 · 账号口令 argon2 哈希 · 审计链防篡改 · 发票/固定资产/薪酬/月结/四表</small></p>
          </Card>
        </>
      )}
      {v === "账套与权限" && (
        <>
          <div className="strip">
            {ctx.d.demo ? "本机演示 · 可自由切换岗位，请勿录入真实财务数据" : "本机独立账套 · 账号密码验证"}
          </div>
          <div className="row bar">
            <small className="push">账套与会计期间由管理员维护；新增期间后，上期余额自动结转为本期期初。</small>
            <button className="btn" onClick={() => ctx.form("新增账套", "book", [["title", "账套名称"]])}>新增账套</button>
            <button className="btn" onClick={() => ctx.form("新增会计期间", "period", [["p", "会计期间", "month"]])}>新增期间</button>
            <button className="btn" onClick={() => ctx.confirm("期末结转损益", "carry_profit", {}, "按门店结转收入/支出到 4103 本年利润；生成待审核凭证，需审核/过账后生效。")}>结转本期损益</button>
          </div>
          <Table
            search={false}
            cols={["岗位", "数据范围", "操作权限"]}
            rows={["制单", "审核", "过账", "审计", "管理层"].map((x, i) => [
              x,
              i === 4 ? "汇总数据" : "全部本地账套",
              [
                "制单、导入、提交、红冲、登记事项",
                "审核、定稿、月结、编制预算、建账",
                "过账、回单核对、关账、反结账复核",
                "凭证与审计链只读",
                "经营概览与汇总报表",
              ][i],
            ])}
          />
        </>
      )}
      {v === "口径注册表" && (
        <Table
          search={false}
          cols={["指标", "标识 · V1", "计算口径"]}
          rows={[
            ["营业收入", "income", "已过账收入类的贷方减借方"],
            ["门店净利润", "profit", "收入净额减全部支出净额"],
            ["老店", "old_store", "2025-01-01 及以前开业，剔除 MF001 / 009 / 019 / 020 / 030 / 048"],
            ["分润", "share", "取保底与正利润比例分成加超额增量的较大值，四舍五入到分"],
            ["预算执行率", "budget", "本期已过账支出 ÷ 本月预算"],
            ["现金余额", "cash", "库存现金及银行存款累计净借额"],
          ]}
        />
      )}
      {v === "运行状态" && (
        <>
          <div className="row bar">
            <small className="push">数据库 / 备份 / 磁盘 / 月结节点巡检（只读）</small>
            <button className="btn" onClick={loadHealth}>刷新巡检</button>
          </div>
          {!health ? (
            <p>正在巡检…</p>
          ) : (
            <>
              {!health.ok && (
                <div className="strip" style={{ borderColor: "#b42318", color: "#b42318" }}>
                  发现 {health.warnings.length} 项告警：{health.warnings.join("；")}
                </div>
              )}
              <Table
                search={false}
                cols={["巡检项", "结果"]}
                rows={[
                  ["数据库大小", health.db_size],
                  ["磁盘剩余", health.disk_free_gb + " GB"],
                  ["最近备份", health.latest_backup
                    ? `${health.latest_backup.name}（${health.latest_backup.age_hours} 小时前 · ${sizeText(health.latest_backup.size)}）`
                    : "无"],
                  ["备份可读校验", health.restore_probe === true ? "通过（pg_restore -l）" : health.restore_probe === false ? "失败" : "无备份"],
                  ["备份文件数", String(health.backup_count)],
                  ["异地备份", health.offsite_dir ? (health.offsite_ready ? health.offsite_dir : "不可访问：" + health.offsite_dir) : "未设置"],
                  ["恢复演练", health.last_restore_drill || "尚未执行"],
                  ["当前期间", health.period
                    ? `${health.period.p} · 节点 ${health.period.step}/15 · ${health.period.closed ? "已关账" : "未关账"}`
                    : "无期间"],
                  ["月结逾期节点", health.overdue.length ? health.overdue.join("、") : "无"],
                  ["有效会话数", String(health.sessions)],
                  ["告警", health.warnings.length ? health.warnings.join("；") : "无"],
                ]}
              />
            </>
          )}
        </>
      )}
      {v === "审计日志" && <Audit ctx={ctx} />}
    </Card>
  );
}
function FileButton({ ctx, op, accept = ".xlsx", label, build }: any) {
  const r = ref<HTMLInputElement>(null);
  const [busy, setBusy] = state(false);
  return (
    <>
      <input
        ref={r}
        type="file"
        accept={accept}
        style={{ display: "none" }}
        onChange={async (e) => {
          const f = e.target.files?.[0];
          if (!f) return;
          setBusy(true);
          try {
            const b64 = await sheetFile(f);
            await ctx.act(op, build(f, b64), label + "已提交");
          } catch (err: any) {
            ctx.msg(err.message);
          } finally {
            setBusy(false);
            e.target.value = "";
          }
        }}
      />
      <button className="btn" disabled={busy} onClick={() => r.current?.click()}>
        <Upload />
        {label}
      </button>
    </>
  );
}
function ImportRegister({ ctx }: any) {
  const [busy, setBusy] = state(false);
  return (
    <form
      className="row"
      onSubmit={async (e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        const file = (f.get("file") as File) || null;
        if (!file) return ctx.msg("请先选择文件");
        setBusy(true);
        try {
          const b64 = await sheetFile(file);
          await ctx.act("import_register", {
            file: b64,
            file_name: file.name,
            kind: f.get("kind"),
            total_a: f.get("total_a"),
            total_b: f.get("total_b"),
            rows: f.get("rows"),
            mapping_version: f.get("mapping_version") || "v1",
            source_type: f.get("source_type") || "手工",
          }, "导入批次已登记");
        } catch (err: any) {
          ctx.msg(err.message);
        } finally {
          setBusy(false);
        }
      }}
    >
      <select name="kind" defaultValue="月报">
        {["日结", "月报", "四表", "合同", "审批", "会员"].map((x) => (
          <option key={x}>{x}</option>
        ))}
      </select>
      <input name="total_a" type="number" step=".01" placeholder="A 合计" required style={{ width: 110 }} />
      <input name="total_b" type="number" step=".01" placeholder="B 合计" required style={{ width: 110 }} />
      <input name="rows" type="number" placeholder="行数" required style={{ width: 80 }} />
      <input name="mapping_version" placeholder="列映射版本" defaultValue="v1" style={{ width: 110 }} />
      <input name="file" type="file" accept=".xlsx,.csv" required />
      <button className="btn" disabled={busy}>登记导入</button>
    </form>
  );
}
function QualityPage({ ctx }: any) {
  const d = ctx.d;
  const [v, setV] = state("四表勾稽");
  const tabs = ["四表勾稽", "独立复算", "差异工单", "节点证据", "审计物证"];
  const r = d.recon_latest;
  return (
    <Card
      title="质控中心 · 四方整改落地"
      tool={
        <div className="row">
          <button className="btn" onClick={() => ctx.act("recon_run", {}, "勾稽已完成")}>
            <RefreshCw />
            运行勾稽
          </button>
          <FileButton ctx={ctx} op="recalc_submit" label="上传独立复算表" build={(_f, b64) => ({ file: b64 })} />
          <button className="btn" onClick={() => ctx.act("evidence_pack", {}, "审计物证包已生成")}>
            <ShieldCheck />
            生成审计物证包
          </button>
          <button className="btn" onClick={() => ctx.download("quality_export")}>
            <Download />
            导出勾稽校验表
          </button>
          <button
            className="btn"
            onClick={() =>
              ctx.form("新增差异工单", "diff_add", [
                ["s", "门店", "store"],
                ["cell", "单元格/项目"],
                ["ours", "我方值"],
                ["theirs", "对方值"],
                ["delta", "差额", "number"],
                ["basis_voucher", "依据凭证号"],
                ["note", "说明"],
              ])
            }
          >
            <Plus />
            差异工单
          </button>
        </div>
      }
    >
      <Tabs items={tabs} v={v} set={setV} />
      {v === "四表勾稽" && (
        <>
          <div className="strip">
            {r
              ? `勾稽 ${r.status} · 差异规则 ${r.diff} 条 · 批次 ${String(r.digest).slice(0, 16)} · ${r.ts}`
              : "尚未运行勾稽。生成四表前自动运行；差≠0 禁止推进节点 7-10。"}
          </div>
          <Table
            search={false}
            cols={["规则", "校验关系", "左值", "右值", "差", "结论"]}
            rows={(r?.rules || []).map((x: any) => [
              x.code,
              x.rule,
              fmt(x.left),
              fmt(x.right),
              fmt(x.diff),
              <Tag>{x.ok ? "相符" : "差异"}</Tag>,
            ])}
          />
        </>
      )}
      {v === "独立复算" && (
        <>
          <div className="strip">
            复算表只读导入，须由审计岗提交；记录源表指纹、口径版本；复算结果 append-only，不复覆盖。
          </div>
          <Table
            search={false}
            cols={["时间", "复算岗", "批次指纹", "口径版本", "差异", "结论", "源文件指纹"]}
            rows={(d.recalc || []).map((x: any) => [
              String(x.ts).slice(0, 19).replace("T", " "),
              x.recacler,
              String(x.batch_digest || "").slice(0, 16),
              String(x.metrics_version || "").slice(0, 16),
              x.diff,
              <Tag>{x.conclusion}</Tag>,
              String(x.file_sha || "").slice(0, 20),
            ])}
          />
        </>
      )}
      {v === "差异工单" && (
        <Table
          search={false}
          cols={["工单", "门店", "单元格", "我方", "对方", "差额", "状态", "门店签", "督导签", "操作"]}
          rows={(d.diff_tickets || []).map((x: any) => [
            x.id,
            x.s,
            x.cell,
            x.ours,
            x.theirs,
            fmt(x.delta),
            <Tag>{x.status}</Tag>,
            x.store_sign_name || "—",
            x.supervisor_sign_name || "—",
            <span className="row">
              {x.store_sign_name ? null : (
                <button
                  className="text"
                  onClick={() =>
                    ctx.form("差异工单 · 门店签", "diff_sign", [
                      ["signer_role", "签署岗位", "text", "门店"],
                      ["signer_name", "签署人"],
                    ], { id: x.id })
                  }
                >
                  门店签
                </button>
              )}
              {x.supervisor_sign_name ? null : (
                <button
                  className="text"
                  onClick={() =>
                    ctx.form("差异工单 · 督导签", "diff_sign", [
                      ["signer_role", "签署岗位", "text", "督导"],
                      ["signer_name", "签署人"],
                    ], { id: x.id })
                  }
                >
                  督导签
                </button>
              )}
              <button
                className="text"
                onClick={() =>
                  ctx.form("差异调整", "diff_adjust", [["note", "调整依据"]], { id: x.id })
                }
              >
                调整
              </button>
            </span>,
          ])}
        />
      )}
      {v === "节点证据" && (
        <>
          <div className="row bar">
            <button
              className="btn"
              onClick={() =>
                ctx.form("6号定稿补签", "node_sign", [
                  ["signer_role", "签署岗位（门店/督导）", "text", "门店"],
                  ["signer_name", "签署人"],
                ], { step: 6 })
              }
            >
              <Plus />
              6号定稿补签
            </button>
          </div>
          <Table
            search={false}
            cols={["节点", "责任岗", "到期日", "状态", "证据说明", "证据指纹", "双签/确认"]}
            rows={(d.nodes || []).map((x: any) => [
              String(x.step).padStart(2, "0") + " " + x.name,
              x.owner,
              x.due_day + " 日",
              <Tag>{x.status}</Tag>,
              x.evidence || "—",
              x.evidence_sha ? String(x.evidence_sha).slice(0, 16) : "—",
              (x.confirms || []).map((c: any) => `${c.signer_role}:${c.signer_name}(${c.decision})`).join(" / ") || x.actor || "—",
            ])}
          />
        </>
      )}
      {v === "审计物证" && (
        <Table
          search={false}
          cols={["时间", "类型", "名称", "SHA256", "操作人"]}
          rows={(d.artifacts || []).map((x: any) => [
            String(x.ts).slice(0, 19).replace("T", " "),
            x.kind,
            x.name,
            String(x.sha256).slice(0, 24),
            x.actor,
          ])}
        />
      )}
    </Card>
  );
}
function DataPage({ ctx }: any) {
  const d = ctx.d;
  const [v, setV] = state("口径注册表");
  const tabs = ["口径注册表", "门店主数据", "导入批次", "变更留痕"];
  return (
    <Card title="数据口径 · 真实口径与导入层" tool={<ImportRegister ctx={ctx} />}>
      <Tabs items={tabs} v={v} set={setV} />
      {v === "口径注册表" && (
        <Table
          search={false}
          cols={["代码", "口径", "规则", "口径值", "生效", "来源"]}
          rows={(d.metrics || []).map((x: any) => [x.code, x.name, x.rule, x.value, x.effective, x.source])}
        />
      )}
      {v === "门店主数据" && (
        <>
          <div className="strip">
            两套 201 不可混用：运营划分表 201=有码 177（确认 171+待确认 6）+无码 24；主数据 201=193 在营+8 闭店。以 A 岗源表复核并标注取数时刻与 sha16。
          </div>
          <Table
            search={false}
            cols={["数据源", "合计", "有码", "已确认", "待确认", "无码", "说明", "SHA256"]}
            rows={(d.store_sources || []).map((x: any) => [
              x.name, x.total, x.coded, x.coded_confirmed, x.coded_pending, x.uncoded, x.note, String(x.sha256).slice(0, 16),
            ])}
          />
        </>
      )}
      {v === "导入批次" && (
        <Table
          search={false}
          cols={["时间", "类型", "文件名", "映射版本", "行数", "A 合计", "B 合计", "差", "来源", "状态", "SHA256"]}
          rows={(d.imports || []).map((x: any) => [
            String(x.ts).slice(0, 19).replace("T", " "),
            x.kind, x.file_name, x.mapping_version, x.total_rows,
            fmt(x.total_a), fmt(x.total_b), fmt(x.diff), x.source_type,
            <Tag>{x.status}</Tag>, String(x.sha256).slice(0, 20),
          ])}
        />
      )}
      {v === "变更留痕" && (
        <Table
          search={false}
          cols={["门店", "变更类型", "原值", "新值", "生效日", "原因", "操作人", "时间"]}
          rows={(d.store_changes || []).map((x: any) => [
            x.s, x.change_type, x.old_value, x.new_value, x.effective_date, x.reason, x.actor,
            String(x.ts).slice(0, 19).replace("T", " "),
          ])}
        />
      )}
    </Card>
  );
}
function MembersPage({ ctx }: any) {
  const d = ctx.d;
  const [v, setV] = state("会员卡");
  const tabs = ["会员卡", "会员流水", "退卡试算", "规则"];
  return (
    <Card
      title="会员储值 · 本金/赠送/押金"
      tool={
        <div className="row">
          <button
            className="btn"
            onClick={() =>
              ctx.form("新开会员卡", "member_card_add", [
                ["s", "门店", "store"],
                ["card_no", "卡号"],
                ["principal", "本金", "number"],
                ["gift", "赠送", "number"],
                ["deposit", "押金", "number"],
                ["joined_at", "开卡日", "date"],
              ])
            }
          >
            <Plus />
            开卡
          </button>
          <button
            className="btn"
            onClick={() =>
              ctx.form("会员消费", "member_tx_add", [
                ["card", "会员卡", "card"],
                ["dt", "日期", "date"],
                ["list_price", "原价", "number"],
                ["paid", "实付", "number"],
                ["discount", "优惠", "number"],
                ["principal_used", "本金扣减", "number"],
                ["gift_used", "赠送扣减", "number"],
                ["note", "说明"],
              ], { kind: "消费" })
            }
          >
            <Plus />
            消费
          </button>
          <button
            className="btn"
            onClick={() =>
              ctx.form("会员充值", "member_tx_add", [
                ["card", "会员卡", "card"],
                ["dt", "日期", "date"],
                ["recharge", "充值金额", "number"],
                ["principal_add", "本金增加", "number"],
                ["gift_add", "赠送增加", "number"],
                ["effective", "是否有效充值（因余额不足支付当次消费）", "bool"],
                ["note", "人工判定留痕"],
              ], { kind: "充值" })
            }
          >
            <Plus />
            充值
          </button>
        </div>
      }
    >
      <Tabs items={tabs} v={v} set={setV} />
      {v === "会员卡" && (
        <Table
          search={false}
          cols={["卡号", "门店", "本金", "赠送", "押金", "状态", "最后有效充值", "退卡应退本金", "操作"]}
          rows={(d.members || []).map((x: any) => [
            x.card_no, x.s, fmt(x.principal), fmt(x.gift), fmt(x.deposit), <Tag>{x.status}</Tag>,
            x.refund?.last_effective || "—", fmt(x.refund?.refundable),
            x.status === "正常" ? (
              <button
                className="text"
                onClick={() =>
                  ctx.form("退卡试算确认", "member_refund", [["note", "人工确认说明"]], { card: x.id })
                }
              >
                退卡
              </button>
            ) : "—",
          ])}
        />
      )}
      {v === "会员流水" && (
        <Table
          search={false}
          cols={["时间", "卡ID", "类型", "原价", "实付", "优惠", "本金扣减", "赠送扣减", "充值", "有效", "说明"]}
          rows={(d.member_txs || []).map((x: any) => [
            String(x.ts).slice(0, 19).replace("T", " "), x.card, x.kind,
            fmt(x.list_price), fmt(x.paid), fmt(x.discount), fmt(x.principal_used),
            fmt(x.gift_used), fmt(x.recharge), x.effective == null ? "—" : x.effective ? "是" : "否", x.note,
          ])}
        />
      )}
      {v === "退卡试算" && (
        <Table
          search={false}
          cols={["卡号", "本金", "赠送", "押金", "上次有效充值后优惠", "应退本金", "负数记0", "状态"]}
          rows={(d.members || []).map((x: any) => [
            x.card_no, fmt(x.principal), fmt(x.gift), fmt(x.deposit),
            fmt(x.refund?.discounts_after), fmt(x.refund?.refundable),
            x.refund?.negative_clamped ? "是（不追缴）" : "否", x.refund?.status,
          ])}
        />
      )}
      {v === "规则" && (
        <div className="strip">
          免费注册即会员；会员价仅限卡内有余额者（用完按原价）。余额=本金+赠送，先扣本金后扣赠送。
          退卡只退本金，赠送不退不折现。应退=本金余额−Σ（最后一次有效充值后的优惠差额）；有效充值=因余额不足支付当次消费而充值（余额充足时充值不算，判不出人工指定留痕）；负数记 0 不追缴。
          消费五项（原价/实付/优惠/本金扣减/赠送扣减）缺一不出结论；押金 200 另算。制度漏洞处备案。
        </div>
      )}
    </Card>
  );
}
function KpiCards({ items }: any) {
  return (
    <div className="kpis">
      {items.map(([t, v, foot, unit = "元"]: any, i: number) => (
        <div className={"kpi k" + i} key={i}>
          <Jewel i={i} />
          <div>
            {t}
            <small>（{unit}）</small>
          </div>
          <b>
            {unit === "元" ? fmt(v) : Number(v).toLocaleString("en-US")}
          </b>
          <footer>{foot}</footer>
        </div>
      ))}
    </div>
  );
}
function InvoicePage({ ctx }: any) {
  const { d, tab, T, form, confirm } = ctx;
  const s = d.invoice_summary || {};
  const canWrite = d.role === "制单" && !d.frozen && !d.period.closed;
  const views = ["销项发票", "进项发票", "增值税试算"];
  const v = views.includes(tab) ? tab : "销项发票";
  const rows = (d.invoices || []).filter((x: any) =>
    v === "进项发票"
      ? x.direction === "进项"
      : v === "销项发票"
        ? x.direction === "销项"
        : true,
  );
  return (
    <>
      <KpiCards
        items={[
          ["销项金额", +s.output_amount, `销项发票 ${s.output_count || 0} 张`],
          ["销项税额", +s.output_tax, "按票面税率计算"],
          ["进项金额", +s.input_amount, `进项发票 ${s.input_count || 0} 张`],
          ["进项税额", +s.input_tax, "本期已登记进项"],
          [
            "应纳增值税",
            +s.payable,
            +s.payable >= 0 ? "销项税额 − 进项税额" : "留抵税额",
          ],
        ]}
      />
      <Card
        title="发票台账"
        tool={
          v === "增值税试算" && canWrite && !d.invoice_recon?.carried ? (
            <button
              className="primary"
              onClick={() =>
                confirm(
                  "结转本期发票税金",
                  "invoice_carry",
                  {},
                  "将生成增值税结转凭证（销项/进项/应纳），并与 2221 应交税费勾稽；结转后不可重复。",
                )
              }
            >
              结转本期税金
            </button>
          ) : (
            canWrite &&
            v !== "增值税试算" && (
              <button
                className="primary"
              onClick={() =>
                form(
                  v === "进项发票" ? "登记进项发票" : "登记销项发票",
                  "invoice_add",
                  [
                    ["num", "发票号码"],
                    ["code", "发票代码"],
                    ["dt", "开票日期", "date", d.period.p + "-01"],
                    [
                      "partner",
                      v === "进项发票" ? "销售方名称" : "购买方名称",
                    ],
                    ["amount", "不含税金额", "number"],
                    ["tax_rate", "税率（%）", "number", 13],
                    ["memo", "备注"],
                  ],
                  { direction: v === "进项发票" ? "进项" : "销项" },
                )
              }
            >
              登记发票
            </button>
            )
          )
        }
      >
        <Tabs items={views} v={v} set={T} />
        {v === "增值税试算" ? (
          <>
            <div className="strip">
              增值税试算依据本期正常状态发票票面税额；结转后生成凭证并与 2221 应交税费勾稽。
              {d.invoice_recon
                ? ` 结转状态：${d.invoice_recon.status}，222103 余额 ${fmt(d.invoice_recon.balance_222103)}，差异 ${fmt(d.invoice_recon.diff)}`
                : ""}
            </div>
            <Table
              search={false}
              cols={["项目", "金额（元）"]}
              rows={[
                ["销项金额（不含税）", +s.output_amount],
                ["销项税额", +s.output_tax],
                ["进项金额（不含税）", +s.input_amount],
                ["进项税额", +s.input_tax],
                ["应纳增值税（销项 − 进项）", +s.payable],
                ["应交税费 222103 账面余额", d.invoice_recon ? +d.invoice_recon.balance_222103 : "—"],
                ["结转差异（账面 − 应纳）", d.invoice_recon ? +d.invoice_recon.diff : "—"],
              ]}
            />
          </>
        ) : (
          <Table
            cols={[
              "开票日期",
              "发票号码",
              "对方单位",
              "不含税金额",
              "税率（%）",
              "税额",
              "价税合计",
              "状态",
              "操作",
            ]}
            limit={10}
            rows={rows.map((x: any) => [
              String(x.dt).slice(0, 10),
              x.num,
              x.partner,
              +x.amount,
              +x.tax_rate,
              +x.tax,
              +x.total,
              x.status,
              x.status === "正常" && canWrite ? (
                <button
                  className="text"
                  onClick={() =>
                    confirm(
                      "作废发票",
                      "invoice_void",
                      { id: x.id },
                      "作废后原票信息保留，状态变为作废，不可恢复。",
                    )
                  }
                >
                  作废
                </button>
              ) : (
                "—"
              ),
            ])}
          />
        )}
      </Card>
    </>
  );
}
function AssetsPage({ ctx }: any) {
  const { d, form, confirm } = ctx;
  const review = d.role === "审核" && !d.frozen && !d.period.closed;
  const list = d.assets || [];
  const orig = sum(list, "original");
  const accum = sum(list, "accum");
  const net = orig - accum;
  const monthly = sum(list, "monthly");
  return (
    <>
      <KpiCards
        items={[
          ["资产原值", orig, `共 ${list.length} 张卡片`],
          ["累计折旧", accum, `已提 ${sum(list, "dep_months")} 项·期`],
          ["资产净值", net, "原值 − 累计折旧"],
          ["月折旧额", monthly, "按直线法逐项计算"],
          [
            "在用资产",
            list.filter((x: any) => x.status === "在用").length,
            "当月新增次月起计提",
            "项",
          ],
        ]}
      />
      <Card
        title="固定资产卡片"
        tool={
          review && (
            <div className="row">
              <button
                className="btn"
                onClick={() =>
                  form("新增固定资产", "asset_add", [
                    ["code", "资产编号（如 FA007）"],
                    ["title", "资产名称"],
                    ["category", "资产类别"],
                    ["s", "使用门店", "store"],
                    ["acquired", "启用日期", "date", d.period.p + "-01"],
                    ["original", "原值（元）", "number"],
                    ["salvage_rate", "残值率（%）", "number", 5],
                    ["life_months", "使用月数", "number", 60],
                  ])
                }
              >
                新增资产
              </button>
              <button
                className="primary"
                onClick={() =>
                  confirm(
                    "计提本期折旧",
                    "asset_depreciate",
                    {},
                    "将为所有在用资产计提本期折旧并生成待审核凭证。",
                  )
                }
              >
                计提折旧
              </button>
            </div>
          )
        }
      >
        <div className="strip">
          直线法 · 当月新增次月起计提 · 净值保留至残值后停止计提
        </div>
        <Table
          cols={[
            "资产编号",
            "资产名称",
            "类别",
            "门店",
            "启用日期",
            "原值",
            "累计折旧",
            "净值",
            "月折旧",
            "状态",
          ]}
          limit={12}
          rows={list.map((x: any) => [
            x.code,
            x.title,
            x.category,
            x.s,
            String(x.acquired).slice(0, 10),
            +x.original,
            +x.accum,
            +x.net,
            +x.monthly,
            x.status,
          ])}
        />
      </Card>
    </>
  );
}
function PayrollsPage({ ctx }: any) {
  const { d, form, confirm, inspect, download, act } = ctx;
  const canWrite = d.role === "制单" && !d.frozen && !d.period.closed;
  const canReview = d.role === "审核" && !d.frozen && !d.period.closed;
  const list = d.payroll || [];
  const employees = d.employees || [];
  return (
    <>
      <KpiCards
        items={[
          ["应发工资", sum(list, "gross"), `本期 ${list.length} 人`],
          ["社保公积金", sum(list, "social"), "个人承担部分"],
          ["个人所得税", sum(list, "tax"), "累计预扣法试算"],
          ["实发工资", sum(list, "net"), "应发 − 社保 − 个税"],
          ["计税人数", list.length, d.period.payroll_locked ? "工资表已锁定" : "10号锁表", "人"],
        ]}
      />
      <Card
        title={"工资表 · " + d.period.p}
        tool={
          <div className="row">
            {canWrite && (
              <button
                className="btn"
                onClick={() =>
                  form(
                    "录入工资",
                    "payroll_add",
                    [
                      ["employee_id", "员工", "employee"],
                      ["gross", "应发工资（元）", "number"],
                      ["social", "社保公积金（元）", "number", 0],
                      ["special", "专项附加扣除（元/月）", "number", 0],
                      ["hours", "工时", "number", 0],
                    ],
                    {},
                    "员工主档取职级/门店；兼职按 6 级保底 15×工时口径校验；个税累计预扣自动试算。",
                  )
                }
              >
                录入工资
              </button>
            )}
            {canWrite && (
              <button
                className="primary"
                onClick={() =>
                  confirm(
                    "生成工资凭证",
                    "payroll_voucher",
                    {},
                    "将按门店汇总生成待审核凭证（借人力成本，贷应付职工薪酬、应交税费、其他应付款）。",
                  )
                }
              >
                生成工资凭证
              </button>
            )}
            {canReview && !d.period.payroll_locked && (
              <button
                className="btn"
                onClick={() =>
                  confirm("锁定工资表", "payroll_lock", {}, "10 号锁表后工资录入禁止；如需修改须先解锁并留痕。")
                }
              >
                <LockKeyhole />
                锁定工资表
              </button>
            )}
            {(canReview || d.role === "审计") && (
              <button className="btn" onClick={() => download("payroll_export")}>
                <Download />
                导出给人事
              </button>
            )}
          </div>
        }
      >
        <div className="strip">
          个税按累计预扣自动计算 · 职级时薪工时主档 · 10 号锁表 · 离职只改状态不删档案
          {d.period.payroll_locked ? " · 本期已锁定" : ""}
        </div>
        <Table
          cols={["门店", "姓名", "职级", "工时", "应发工资", "社保公积金", "专项附加", "个税", "实发工资", "凭证"]}
          limit={12}
          rows={list.map((x: any) => [
            x.s,
            x.employee,
            x.grade || "—",
            x.hours == null ? "—" : +x.hours,
            +x.gross,
            +x.social,
            +x.special,
            +x.tax,
            +x.net,
            x.voucher ? (
              <button
                className="text"
                onClick={() =>
                  inspect(d.vouchers.find((t: any) => t.id === x.voucher))
                }
              >
                已生成
              </button>
            ) : (
              "—"
            ),
          ])}
        />
      </Card>
      <Card
        title="员工主档 · 职级时薪工时"
        tool={
          canReview && (
            <button
              className="btn"
              onClick={() =>
                form("新增员工", "employee_add", [
                  ["code", "工号（如 E007）"],
                  ["name", "姓名"],
                  ["s", "门店", "store"],
                  ["grade", "职级（1-7）", "number", 1],
                  ["hired", "入职日", "date", d.period.p + "-01"],
                ])
              }
            >
              <Plus />
              新增员工
            </button>
          )
        }
      >
        <div className="strip">
          MF126 七级 · 兼职 6 级保底 15×工时 · 2027-01 拟改四档（职级表配置化）
        </div>
        <Table
          search={false}
          cols={["工号", "姓名", "门店", "职级", "状态", "入职", "离职", "操作"]}
          rows={employees.map((x: any) => [
            x.code, x.name, x.s, x.grade, <Tag>{x.status}</Tag>,
            x.hired ? String(x.hired).slice(0, 10) : "—",
            x.left_on ? String(x.left_on).slice(0, 10) : "—",
            x.status === "在职" && canReview ? (
              <button
                className="text"
                onClick={() =>
                  confirm(
                    "办理离职",
                    "employee_leave",
                    { id: x.id, left_on: d.period.p + "-01" },
                    "只改写离职状态，严禁删除聊天记录、档案或任何历史数据。",
                  )
                }
              >
                离职
              </button>
            ) : "—",
          ])}
        />
      </Card>
    </>
  );
}
function Drawer({ ctx, m, close }: any) {
  const { d, go, act, form, inspect, edit, confirm, download, period } = ctx,
    x = m.x,
    u = d.role;
  const can = u === "制单" && !d.frozen && !d.period.closed;
  const [q, Q] = state("");
  let found = q
    ? d.vouchers
        .filter((v) =>
          [v.memo, v.approval, num(v.n), v.s].join(" ").includes(q),
        )
        .slice(0, 20)
    : d.vouchers.filter((v) => !["已作废", "已过账"].includes(v.status));
  let stores = q
    ? d.stores.filter((s) => (s.title + s.id).includes(q)).slice(0, 8)
    : d.stores.filter((s) => s.profit < 0);
  return (
    <div
      className="mask"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) close();
      }}
    >
      <aside className="drawer">
        <header>
          <h2>{m.title}</h2>
          <button className="ico" onClick={close}>
            <X />
          </button>
        </header>
        {m.type === "form" && <Form ctx={ctx} m={m} />}
        {m.type === "edit" && <Editor ctx={ctx} seed={x} />}
        {m.type === "compare" && <Importer ctx={ctx} compare />}
        {m.type === "import" && <Importer ctx={ctx} />}
        {m.type === "confirm" && (
          <>
            <p>{m.hint || "操作将写入审计日志，请确认相关信息。"}</p>
            <footer className="actions">
              <button className="btn" onClick={close}>
                取消
              </button>
              <button
                className="primary"
                onClick={() => act(m.op, m.extra, "操作成功")}
              >
                确认{m.title}
              </button>
            </footer>
          </>
        )}
        {m.type === "search" && (
          <>
            <label className="find">
              <Search />
              <input
                autoFocus
                placeholder="搜索功能、凭证号、摘要、门店或审批号"
                value={q}
                onChange={(e) => Q(e.target.value)}
              />
            </label>
            <div className="wrap">
              {pages.map(
                (t, i) =>
                  t.includes(q) &&
                  (u !== "管理层" || [0, 5].includes(i)) && (
                    <button key={i} className="btn" onClick={() => go(i)}>
                      {t}
                    </button>
                  ),
              )}
            </div>
            <h3>
              {q ? "匹配门店" : "亏损预警"} · {stores.length}
            </h3>
            {stores.map((t) => (
              <button className="result" key={t.id} onClick={() => ctx.show(t)}>
                {t.id}　{t.title}
                <b>{fmt(t.profit)}</b>
              </button>
            ))}
            <h3>
              {q ? "匹配凭证" : "待处理凭证"} · {found.length}
            </h3>
            {found.map((t) => (
              <button key={t.id} className="result" onClick={() => inspect(t)}>
                {num(t.n)}　{t.memo}
                <Tag>{t.status}</Tag>
              </button>
            ))}
          </>
        )}
        {m.type === "store" && (
          <>
            <div className="strip">
              {x.id}　{x.area}　开业 {x.opened}
            </div>
            <h2>净利润　¥ {fmt(x.profit)}</h2>
            <Table
              search={false}
              cols={["科目", "类别", "发生净额"]}
              rows={d.accounts
                .filter((a) => ["收入", "支出"].includes(a.kind))
                .map((a) => [
                  a.title,
                  a.kind,
                  (x.detail?.[a.id] || 0) * (a.kind === "收入" ? -1 : 1),
                ])}
            />
            <footer className="actions">
              <button className="primary" onClick={() => go(1, x.id)}>
                查看门店凭证 <ArrowRight />
              </button>
            </footer>
          </>
        )}
        {m.type === "account" && (
          <Table
            cols={["凭证号", "摘要", "门店", "状态"]}
            rows={d.vouchers
              .filter((t) => t.codes.includes(x.id) && t.status === "已过账")
              .map((t) => [num(t.n), t.memo, t.s, t.status, t])}
            on={inspect}
          />
        )}
        {m.type === "share" && (
          <>
            <h3>
              {storeName(d, x.s)} · {x.partner}
            </h3>
            <div className="strip">
              应转 ¥ {fmt(x.due)} <Tag>{x.status}</Tag>
            </div>
            <p>门店净利润　{fmt(x.profit)} 元</p>
            <p>
              分润比例　{fmt(x.rate)}%　保底　{fmt(x.floor_amt)} 元
            </p>
            <p>
              超过 {fmt(x.threshold)} 元的部分另加 {fmt(x.extra)}%
            </p>
            <p>
              实转　{fmt(x.t?.paid)}　{x.t?.note}
            </p>
            {x.t && <p>差异　{fmt(x.t.paid - x.due)}</p>}
            {u === "过账" && [10, 11].includes(d.period.step) && (
              <button
                className="primary"
                onClick={() =>
                  form(
                    "登记回单",
                    "receipt",
                    [
                      ["paid", "实转金额", "number"],
                      ["note", "回单号或差异说明"],
                    ],
                    { s: x.s, partner: x.partner },
                  )
                }
              >
                登记回单
              </button>
            )}
          </>
        )}
        {m.type === "voucher" && (
          <>
            <div className="row">
              <h3>
                {x.dt}　{storeName(d, x.s)}
              </h3>
              <Tag>{x.status}</Tag>
            </div>
            <p>{x.memo}</p>
            <Table
              search={false}
              limit={120}
              cols={["科目", "辅助项", "借方", "贷方"]}
              rows={m.lines.map((t) => [
                t.code + " " + d.accounts.find((a) => a.id === t.code)?.title,
                Object.values(t.dim).join(" · ") || "—",
                t.amt > 0 ? +t.amt : null,
                t.amt < 0 ? -t.amt : null,
              ])}
            />
            <div className="strip">
              借贷合计　¥ {fmt(x.total)}
              <Tag>平衡</Tag>
            </div>
            <p>
              制单　{x.maker}　　 审核　{x.reviewer || "—"}　　 过账　
              {x.poster || "—"}
            </p>
            <p>
              来源　{x.source}　　 审批号　{x.approval || "—"}
            </p>
            {x.filename && (
              <button
                className="text"
                onClick={() => download("download", { id: x.id })}
              >
                <Download />
                {x.filename} · {x.digest.slice(0, 12)}
              </button>
            )}
            <footer className="actions">
              {can && (
                <button
                  className="btn"
                  onClick={() =>
                    edit({
                      s: x.s,
                      memo: x.memo,
                      lines: m.lines,
                      source: x.source === "审批" ? "审批" : "手工",
                    })
                  }
                >
                  复制制单
                </button>
              )}
              {can &&
                !x.rev &&
                ["草稿", "待审核", "待过账"].includes(x.status) && (
                  <button
                    className="btn red"
                    onClick={() => confirm("作废", "作废", { id: x.id })}
                  >
                    作废
                  </button>
                )}
              {u === "制单" &&
                !x.rev &&
                !x.reversed &&
                x.status === "已过账" && (
                  <button
                    className="btn red"
                    onClick={() =>
                      form(
                        "生成红冲凭证",
                        "红冲",
                        [["dt", "冲销日期（开放期间）", "date", today]],
                        { id: x.id },
                      )
                    }
                  >
                    红冲
                  </button>
                )}
              {x.reversed && <Tag>已发起红冲</Tag>}
              {!d.frozen &&
                ["提交", "审核", "过账"].map(
                  (op, i) =>
                    ["草稿", "待审核", "待过账"][i] === x.status &&
                    ["制单", "审核", "过账"][i] === u && (
                      <button
                        key={i}
                        className="primary"
                        onClick={() =>
                          confirm(
                            op,
                            op,
                            { id: x.id },
                            num(x.n) + "　" + x.memo + "　¥ " + fmt(x.total),
                          )
                        }
                      >
                        {op}
                      </button>
                    ),
                )}
            </footer>
          </>
        )}
      </aside>
    </div>
  );
}
const sub = [
  [],
  ["全部", "待处理", "待审核", "待过账", "已过账"],
  ["资产", "负债", "权益", "收入", "支出"],
  [],
  ["全部", "待核对", "差异", "相符"],
  ["利润表", "资产负债表", "现金流量表", "权益变动表"],
  ["全部", "老店", "亏损", "缺报"],
  [],
  ["审批", "发票", "资产", "工资"],
  ["销项发票", "进项发票", "增值税试算"],
  [],
  [],
  ["账套与权限", "口径注册表", "审计日志"],
  [],
  [],
  [],
  [],
  [],
  [],
];
function Bars({ ctx }: any) {
  let { page, d, period, show, tab } = ctx;
  let shop = page === 6;
  let rows = shop
    ? d.stores
        .filter((x) =>
          tab === "亏损"
            ? x.profit < 0
            : tab === "老店"
              ? x.old
              : tab.startsWith("督导")
                ? tab === x.area
                : tab === "缺报"
                  ? !x.qty
                  : true,
        )
        .sort((a, b) => b.profit - a.profit)
        .slice(0, 10)
        .map((x) => [x.title, +x.income, +x.cost, x])
    : d.periods
        .slice(0, 12)
        .reverse()
        .map((x) => [
          x.p.slice(5) + " 月",
          +x.budget,
          sum(
            d.trend.filter((t) => t.dt.startsWith(x.p)),
            "cost",
          ),
          x,
        ]);
  const max = Math.max(1, ...rows.flatMap((x) => [x[1], x[2]]));
  return (
    <Card
      title={shop ? "按净利润排序 · 前十家门店" : "预算与实际支出"}
      tool={
        <div className="row legend">
          <i />
          {shop ? "收入" : "预算"}
          <i style={{ background: "#12bba9" }} />
          支出
        </div>
      }
    >
      <div className="bars" key={tab}>
        {rows.map(([t, a, b, x]) => (
          <button key={t} onClick={() => (shop ? show(x) : period(x.p, 7))}>
            <div>
              <span style={{ height: Math.max(0, (100 * a) / max) + "%" }} />
              <span style={{ height: Math.max(0, (100 * b) / max) + "%" }} />
            </div>
            <small>{t}</small>
            <label>
              {t}
              <br />
              {shop ? "收入" : "预算"}　{fmt(a)}
              <br />
              支出　{fmt(b)}
            </label>
          </button>
        ))}
      </div>
    </Card>
  );
}
function IntegrationPage({ ctx }: any) {
  const d = ctx.d;
  const it = d.integration || {};
  const [apText, setApText] = state("");
  const [posText, setPosText] = state("");
  const [busy, setBusy] = state(false);
  const p = d.period?.p || "";
  const doImport = async (op: string, text: string, label: string) => {
    if (!text.trim()) return ctx.msg("请先粘贴 CSV");
    setBusy(true);
    try {
      await ctx.act(op, { text }, label);
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <Card title="企微审批 → 凭证">
        <div className="kpis">
          <div className="kpi"><small>本期审批来源凭证</small><b>{it.approval ?? 0}</b><footer>已导入优先跳过同审批单号</footer></div>
          <div className="kpi"><small>本期 POS 日结凭证</small><b>{it.pos ?? 0}</b><footer>按门店 + 日期幂等</footer></div>
        </div>
        <p><small>将从企业微信审批导出的记录整理为 CSV：审批单号,日期,门店,摘要,金额（可选第 6、7 列为借方、贷方科目，默认 6602 其他费用 / 1002 银行存款）。导入后生成待审核凭证，重复审批单号自动跳过。</small></p>
        <textarea
          value={apText}
          onChange={(e: any) => setApText(e.target.value)}
          rows={4}
          placeholder={`SP-202611-001,${p || "2026-11"}-08,MF001,门店水电费,1280.50`}
          style={{ width: "100%", boxSizing: "border-box", fontFamily: "monospace", padding: 10, borderRadius: 8, border: "1px solid var(--line)" }}
        />
        <div className="row bar">
          <span className="push" />
          <button className="btn" disabled={busy} onClick={() => doImport("approval_import", apText, "审批单已导入")}>导入审批单</button>
        </div>
      </Card>
      <Card title="POS 日结 → 凭证">
        <p><small>格式：日期,门店,销售额,成本；销售额生成 1002/6001，成本生成 6401/1405。按门店 + 日期幂等，重复导入自动跳过。只导入汇总到日结凭证，不替代门店明细核对。</small></p>
        <textarea
          value={posText}
          onChange={(e: any) => setPosText(e.target.value)}
          rows={4}
          placeholder={`${p || "2026-11"}-08,MF001,3860.00,920.00`}
          style={{ width: "100%", boxSizing: "border-box", fontFamily: "monospace", padding: 10, borderRadius: 8, border: "1px solid var(--line)" }}
        />
        <div className="row bar">
          <span className="push" />
          <button className="btn" disabled={busy} onClick={() => doImport("pos_daily_import", posText, "POS 日结已导入")}>导入 POS 日结</button>
        </div>
      </Card>
    </>
  );
}

function BankPage({ ctx }: any) {
  const d = ctx.d;
  const b = d.bank || {};
  const [csv, setCsv] = state("");
  const [busy, setBusy] = state(false);
  const money = (v: any) =>
    v === null || v === undefined ? "—" : Number(v).toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const importCsv = async () => {
    if (!csv.trim()) return ctx.msg("请先粘贴银行流水 CSV");
    setBusy(true);
    try {
      await ctx.act("bank_import", { csv }, "银行流水已导入");
      setCsv("");
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <Card title="银企对账 · 银行流水与账面 1002">
        <div className="kpis">
          <div className="kpi"><small>账面银行存款</small><b>{money(b.book_balance)}</b><footer>科目 1002 期末余额</footer></div>
          <div className="kpi"><small>银行对账单余额</small><b>{money(b.bank_balance)}</b><footer>最近一条流水余额</footer></div>
          <div className="kpi"><small>差额（银行−账面）</small><b>{money(b.diff)}</b><footer>{b.diff === 0 ? "已平" : "待查明未达账项"}</footer></div>
          <div className="kpi"><small>未匹配流水</small><b>{b.unmatched ?? 0}</b><footer>已匹配 {b.matched ?? 0} / 共 {b.total ?? 0}</footer></div>
        </div>
        <p><small>导入格式：日期,摘要,收入,支出,余额,流水号（第一行可为表头）；同一流水重复导入自动跳过。自动匹配只匹配已过账凭证中 1002 科目、金额一致且日期相差 ≤7 天的分录。</small></p>
      </Card>
      <Card title="导入银行流水" tool={<button className="btn" disabled={busy} onClick={importCsv}><Upload /> 导入</button>}>
        <textarea
          value={csv}
          onChange={(e: any) => setCsv(e.target.value)}
          placeholder={"2026-11-01,销售回款,12800.00,0,52800.00,B001\n2026-11-02,支付货款,0,3600.00,49200.00,B002"}
          rows={5}
          style={{ width: "100%", boxSizing: "border-box", fontFamily: "monospace", padding: 10, borderRadius: 8, border: "1px solid var(--line)" }}
        />
        <div className="row bar">
          <small className="push">仅导入当前期间 {d.period?.p}</small>
          <button className="btn" disabled={busy || !b.unmatched} onClick={() => ctx.act("bank_auto_match", {}, "自动匹配完成")}>自动匹配</button>
        </div>
      </Card>
      <Card title="流水明细">
        <Table
          search={false}
          cols={["日期", "摘要", "收入", "支出", "余额", "流水号", "匹配状态"]}
          rows={(d.bank_txs || []).map((x: any) => [
            x.dt,
            x.summary,
            +x.inflow ? money(x.inflow) : "—",
            +x.outflow ? money(x.outflow) : "—",
            money(x.balance),
            x.ref || "—",
            x.status === "已匹配" ? "已匹配 · 凭证#" + x.matched_v : x.status,
          ])}
        />
      </Card>
    </>
  );
}

function OpeningPage({ ctx }: any) {
  const d = ctx.d;
  const rows = d.opening_rows || [];
  const [text, setText] = state("");
  const [busy, setBusy] = state(false);
  effect(() => {
    setText(rows.map((x: any) => `${x.code},${x.amt}`).join("\n"));
  }, [JSON.stringify(rows)]);
  const dr = rows.filter((x: any) => Number(x.amt) > 0).reduce((a: number, x: any) => a + Number(x.amt), 0);
  const cr = Math.abs(rows.filter((x: any) => Number(x.amt) < 0).reduce((a: number, x: any) => a + Number(x.amt), 0));
  const save = async () => {
    if (!text.trim()) return ctx.msg("请输入期初余额");
    setBusy(true);
    try {
      await ctx.act("opening_import", { text }, "期初余额已保存");
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <Card title="期初余额 · 借正贷负">
        <div className="kpis">
          <div className="kpi"><small>期初借方合计</small><b>{dr.toLocaleString("zh-CN", { minimumFractionDigits: 2 })}</b><footer>正数行</footer></div>
          <div className="kpi"><small>期初贷方合计</small><b>{cr.toLocaleString("zh-CN", { minimumFractionDigits: 2 })}</b><footer>负数行绝对值</footer></div>
          <div className="kpi"><small>试算平衡</small><b>{dr === cr ? "平衡" : "不平衡"}</b><footer>{rows.length} 个科目</footer></div>
          <div className="kpi"><small>当前期间</small><b>{d.period?.p}</b><footer>{d.frozen ? "已冻结" : "可编辑"}</footer></div>
        </div>
        <p><small>期初余额用于首个启用期间及后续连续期间；每行格式为“科目代码,金额”，借方为正、贷方为负，合计必须为 0。已过账的历史期间会自动结转为下期期初，无需重复录入。</small></p>
      </Card>
      <Card title="编辑期初" tool={<button className="btn" disabled={busy} onClick={save}><Check /> 保存期初</button>}>
        <textarea
          value={text}
          onChange={(e: any) => setText(e.target.value)}
          placeholder={"1002,100000\n2202,-100000"}
          rows={7}
          style={{ width: "100%", boxSizing: "border-box", fontFamily: "monospace", padding: 10, borderRadius: 8, border: "1px solid var(--line)" }}
        />
      </Card>
      <Card title="当前期初明细">
        <Table
          search={false}
          cols={["科目", "科目名称", "期初金额（借正贷负）"]}
          rows={rows.map((x: any) => [x.code, x.title, +x.amt])}
        />
      </Card>
      <Card title="年结 · 本年利润转利润分配" tool={<button className="btn" disabled={busy} onClick={() => ctx.confirm("年末结转本年利润", "year_close", {}, "仅在 12 月期间执行；将 4103 本年利润转入 4104 利润分配，生成待审核凭证，需审核过账后生效。")}>年末结转</button>}>
        <p><small>年末结转将按门店把 4103 本年利润余额转入 4104 利润分配（未分配利润）；生成 source=结转 的待审核凭证，审核并过账后生效。只影响权益科目，不影响本期利润。</small></p>
      </Card>
    </>
  );
}

function App() {
  const [mode, Mode] = state<any>({}),
    [d, D] = state<any>(null),
    [page, Page] = state(0),
    [tab, T] = state(""),
    [m, M] = state<any>(null),
    [toast, Toast] = state(""),
    [mini, Mini] = state(false),
    [fly, Fly] = state(-1),
    [menu, Menu] = state(""),
    [busy, B] = state(false);
  const timer = ref<any>(0),
    hover = ref<any>(0),
    guard = ref(false),
    views = ref({}),
    no = ref(0);
  const msg = (t) => {
    Toast(t);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => Toast(""), 3600);
  };
  const go = (i, t?) => {
    clearTimeout(hover.current);
    if (d?.role === "管理层" && ![0, 5].includes(i)) i = 5;
    views.current[page] = tab;
    Page(i);
    T(t ?? views.current[i] ?? "");
    M(null);
    Menu("");
    Fly(-1);
    window.scrollTo(0, 0);
  };
  const load = async (l = d?.ledger || 1, p = d?.period?.p || "") => {
    const id = ++no.current;
    let v = await call("state", { l, p });
    if (id === no.current) D(v);
  };
  const login = async (account, password = "", role = "") => {
    try {
      const res = await call("login", { account, role, password });
      try {
        if (account && mode.account_login) localStorage.setItem("astraea_account", account);
      } catch {}
      const m = await call("mode");
      Mode({ ...mode, ...m });
      Menu("");
      M(null);
      Page(0);
      T("");
      await load(m.book || 1, "");
      if (res.password_expired) msg("密码已到期，请尽快修改密码");
    } catch (e) {
      msg(e.message);
    }
  };
  const reset = () => {
    no.current++;
    D(null);
    M(null);
    Mode((o) => ({ ...o, role: null }));
    Menu("");
  };
  effect(() => {
    call("mode")
      .then(async (v) => {
        Mode(v);
        if (!v.role && v.demo) {
          await call("login", { role: "制单" });
          Mode({ ...v, role: "制单" });
        }
        if (v.role || v.demo) await load(v.book || 1, "");
      })
      .catch((e) => msg(e.message));
    window.addEventListener("expired", reset);
    const key = (e) => {
      if (e.key === "Escape") {
        M(null);
        Menu("");
        Fly(-1);
      }
      if ((e.metaKey || e.ctrlKey) && e.key === "k") {
        e.preventDefault();
        M({ type: "search", title: "全局搜索" });
      }
    };
    window.addEventListener("keydown", key);
    return () => {
      window.removeEventListener("keydown", key);
      window.removeEventListener("expired", reset);
    };
  }, []);
  const period = async (p, i = page, l = d.ledger) => {
    try {
      await load(l, p);
      go(i, "");
    } catch (e) {
      msg(e.message);
    }
  };
  const api = (op, b = {}) => call(op, { p: d.period?.p, l: d.ledger, ...b });
  const act = async (op, b = {}, success = "已完成") => {
    if (guard.current) return;
    guard.current = true;
    B(true);
    try {
      if (op === "红冲") b = { ...b, p: b["dt"].slice(0, 7) };
      const r = await api(op, b);
      M(null);
      msg(success);
      if (op === "book" || op === "period") {
        await period(b["p"] || "", 0, r.l || d.ledger);
      } else await load();
    } catch (e) {
      msg(e.message);
    } finally {
      guard.current = false;
      B(false);
    }
  };
  const download = async (op, b = {}) => {
    try {
      await api(op, b);
      msg("已生成下载文件");
    } catch (e) {
      msg(e.message);
    }
  };
  const open = (x) => {
    clearTimeout(hover.current);
    Menu("");
    Fly(-1);
    M(x);
  };
  const inspect = async (x) => {
    try {
      const lines = await api("detail", { id: x.id });
      open({ type: "voucher", title: "记账凭证 · " + num(x.n), lines, x });
    } catch (e) {
      msg(e.message);
    }
  };
  const show = (x) => open({ type: "store", title: x.title, x });
  const edit = (x?) => {
    if (!d.stores.length) return msg("请先由审核岗新增门店");
    open({ type: "edit", title: "新建凭证", x });
  };
  const form = (title, op, fields, extra = {}, hint = "") =>
    open({ type: "form", title, op, fields, extra, hint });
  const confirm = (title, op, extra, hint = "") =>
    open({ type: "confirm", title, op, extra, hint });
  const ctx = {
    d,
    page,
    go,
    tab,
    T,
    period,
    api,
    act,
    inspect,
    show,
    open,
    edit,
    form,
    confirm,
    download,
    msg,
  };
  const notice = toast && <div className="toast">{toast}</div>;
  const savedAccount = (() => {
    try {
      return localStorage.getItem("astraea_account") || "";
    } catch {
      return "";
    }
  })();
  const auth = (
    <form
      className="auth"
      onSubmit={(e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        login(
          String(f.get("account") || f.get("role") || ""),
          String(f.get("password") || ""),
          String(f.get("role") || ""),
        );
      }}
    >
      <h3>{mode.account_login ? "登录工作台" : "选择岗位"}</h3>
      {mode.account_login ? (
        <>
          <input
            name="account"
            placeholder="账号"
            autoComplete="username"
            defaultValue={savedAccount}
            autoFocus
            required
          />
          <input
            name="password"
            type="password"
            placeholder="密码"
            autoComplete="current-password"
            required
          />
        </>
      ) : (
        <>
          <select name="role" defaultValue={d?.role}>
            {mode.roles?.map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
          {!mode.demo && (
            <input
              name="password"
              type="password"
              placeholder="岗位口令"
              required
            />
          )}
        </>
      )}
      <button className="primary">进入工作台</button>
    </form>
  );
  if (!d)
    return (
      <div className="signin">
        <Brand />
        <h2>Astraea Finance　财务管理工作台</h2>
        {mode.roles && !mode.role ? auth : <p>正在读取账套…</p>}
        {notice}
      </div>
    );
  const manager = d.role === "管理层",
    pr = d.period,
    book = d.books.find((x) => x.id === d.ledger);
  const switchMenu = (k) => Menu(menu === k ? "" : k);
  const leave = () => {
    clearTimeout(hover.current);
    hover.current = setTimeout(() => Fly(-1), 230);
  };
  const enter = (i) => {
    clearTimeout(hover.current);
    if (fly !== i) hover.current = setTimeout(() => Fly(i), 130);
  };
  const canWrite = d.role === "制单" && !d.frozen && !pr?.closed;
  const count = d.vouchers?.filter(
    (x) => !["已过账", "已作废"].includes(x.status),
  ).length;
  return (
    <div
      className={"shell " + (mini ? "mini" : "")}
      onClick={() => {
        Menu("");
        Fly(-1);
      }}
    >
      <nav>
        <div className="brand">
          <Brand />
          <div>
            Astraea <span>plan</span>
            <small>财务管理工作台</small>
          </div>
        </div>
        <div className="navbody">
          {pages.map((title, i) => {
            if (manager && ![0, 5].includes(i)) return null;
            const Icon = icons[i];
            return (
              <React.Fragment key={i}>
                {[1, 5, 9, 12].includes(i) && (
                  <h6>{{ 1: "财务核算", 5: "经营管理", 9: "业务专项", 12: "平台" }[i]}</h6>
                )}
                <div
                  className="navitem"
                  onMouseEnter={() => enter(i)}
                  onMouseLeave={leave}
                >
                  <button
                    aria-label={title}
                    className={"navbtn " + (page === i ? "picked" : "")}
                    onClick={(e) => {
                      clearTimeout(hover.current);
                      go(i, "");
                    }}
                    onFocus={() => enter(i)}
                  >
                    <Icon />
                    <span>{title}</span>
                    {sub[i].length > 0 && <ChevronRight className="arr" />}
                  </button>
                  {fly === i && !!sub[i].length && (
                    <div className="fly" onMouseEnter={() => enter(i)}>
                      <h4>{title}</h4>
                      {sub[i].map((t) => (
                        <button key={t} onClick={() => go(i, t)}>
                          {t}
                          <ChevronRight />
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              </React.Fragment>
            );
          })}
        </div>
        <Waves />
        <div className="storage">
          <span />
          本机运行 · V2.3.0
        </div>
      </nav>
      <main>
        <div className="top" onClick={(e) => e.stopPropagation()}>
          <button
            className="ico collapse"
            aria-label="切换导航"
            onClick={() => Mini(!mini)}
          >
            <PanelLeft />
          </button>
          <span className="divider" />
          <div className="relative">
            <button className="org" onClick={() => switchMenu("book")}>
              <Building2 />
              {book.title}
              <ChevronDown />
            </button>
            {menu === "book" && (
              <div className="menu left">
                {d.books.map((x) => (
                  <button key={x.id} onClick={() => period("", 0, x.id)}>
                    {x.title}
                    {d.ledger === x.id && <Check />}
                  </button>
                ))}
              </div>
            )}
          </div>
          {mode.demo && (
            <span className="demo">{/真实/.test(book.title) ? "真实账套" : "模拟账套"}</span>
          )}
          <button
            className="search push"
            onClick={() => open({ type: "search", title: "全局搜索" })}
          >
            <Search />
            <span>搜索凭证、门店、功能</span>
            <kbd>⌘ K</kbd>
          </button>
          <button
            className="ico bell"
            aria-label="待办提醒"
            onClick={() => open({ type: "search", title: "待办与预警" })}
          >
            <Bell />
            {!!count && <i />}
          </button>
          {mode.admin && (
            <button
              className="ico"
              aria-label="系统设置"
              title="系统设置"
              onClick={() => go(12, "")}
            >
              <Settings />
            </button>
          )}
          <span className="divider" />
          <div className="relative">
            <button className="profile" onClick={() => switchMenu("profile")}>
              <span>{d.role.slice(0, 1)}</span>
              <div>
                {d.role === "制单" ? "财务 B 岗" : d.role + "岗"}
                <small>
                  {d.role} · {manager ? "经营总览" : "财务部"}
                </small>
              </div>
              <ChevronDown />
            </button>
            {menu === "profile" && (
              <div className="menu">
                {mode.demo ? (
                  <>
                    <h4>本机模拟 · 切换岗位</h4>
                    {mode.roles.map((x) => (
                      <button key={x} onClick={() => login(x)}>
                        {x}岗{x === d.role && <Check />}
                      </button>
                    ))}
                  </>
                ) : (
                  auth
                )}
                <button onClick={() => call("logout").then(reset)}>
                  <LogOut />
                  退出登录
                </button>
              </div>
            )}
          </div>
        </div>
        <div
          className="content"
          key={d.ledger + "-" + page + "-" + (pr?.p || "")}
        >
          <div className="title">
            <h1>{page === 0 ? "财务工作台" : pages[page]}</h1>
            {pr && (
              <>
                <label className="month">
                  <CalendarDays />
                  {pr.p.replace("-", " 年 ")} 月<ChevronDown />
                  <select
                    aria-label="会计期间"
                    value={pr.p}
                    onChange={(e) => period(e.target.value)}
                  >
                    {d.periods.map((x) => (
                      <option key={x.p}>{x.p}</option>
                    ))}
                  </select>
                </label>
                <div className="row push">
                  <button
                    className="btn"
                    title="刷新"
                    onClick={() =>
                      load()
                        .then(() => msg("数据已刷新"))
                        .catch((e) => msg(e.message))
                    }
                  >
                    <RefreshCw />
                  </button>
                  {["制单", "审核", "过账"].includes(d.role) && (
                    <button className="btn" onClick={() => download("export")}>
                      <Download />
                      导出报表
                    </button>
                  )}
                  {canWrite && (
                    <button className="primary" onClick={() => edit()}>
                      <Plus />
                      新建凭证
                    </button>
                  )}
                </div>
              </>
            )}
          </div>
          {d.empty ? (
            <Card title="此账套尚未启用期间">
              {d.role === "审核" && (
                <button
                  className="primary"
                  onClick={() =>
                    form("新增会计期间", "period", [["p", "会计期间", "month"]])
                  }
                >
                  新增期间
                </button>
              )}
            </Card>
          ) : !page ? (
            <Dashboard {...ctx} />
          ) : (
            <>
              {[6, 7].includes(page) && <Bars ctx={ctx} />}
              <Module ctx={ctx} />
            </>
          )}
        </div>
      </main>
      {m && pr && (
        <Drawer key={m.type + m.title} ctx={ctx} m={m} close={() => M(null)} />
      )}
      {d.empty && m?.type === "form" && (
        <Drawer ctx={ctx} m={m} close={() => M(null)} />
      )}
      {busy && <div className="loading" />}
      {notice}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
