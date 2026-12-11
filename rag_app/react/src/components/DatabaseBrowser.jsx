import { useEffect, useMemo, useState } from "react";

const ORDER = [
  "equipment",
  "equipment_parameters",
  "alarm_events",
  "fault_events",
  "maintenance_records",
  "sys_host",
  "sys_electric",
  "sys_hydraulic",
  "sys_steering",
  "sys_pneumatic",
  "sys_cooling",
  "sys_fuel",
  "sys_monitor",
  "v_system_faults",
];

const LABELS = {
  equipment: "设备台账",
  equipment_parameters: "设备参数",
  alarm_events: "报警记录",
  fault_events: "故障记录",
  maintenance_records: "检修记录",
  sys_host: "主机系统",
  sys_electric: "电气系统",
  sys_hydraulic: "液压系统",
  sys_steering: "操舵系统",
  sys_pneumatic: "气动系统",
  sys_cooling: "冷却与泵组",
  sys_fuel: "燃油系统",
  sys_monitor: "监测报警",
  v_system_faults: "跨系统视图",
};

const SYSTEM_KEYS = ORDER.filter((key) => key.startsWith("sys_"));

const FIELD_LABELS = {
  id: "序号",
  code: "设备编号",
  name: "名称",
  category: "类型",
  model: "型号",
  manufacturer: "厂家",
  location: "位置",
  commissioned_on: "投用日期",
  notes: "备注",
  equipment_id: "设备ID",
  equipment_code: "设备编号",
  value: "数值",
  unit: "单位",
  updated_at: "更新时间",
  record_id: "记录编号",
  occurred_at: "发生时间",
  alarm_code: "报警代码",
  severity: "严重度",
  description: "说明",
  resolved_at: "解除时间",
  fault_code: "故障代码",
  performed_at: "检修时间",
  maintenance_type: "检修类型",
  technician: "检修人员",
  next_due_at: "下次检修时间",
  component: "部件",
  model_aliases: "型号别名",
  year_from: "起始年份",
  year_to: "截止年份",
  symptom: "典型问题",
  cause: "可能原因",
  action: "处置措施",
  spare_part: "需备件",
  interval_hours: "建议检修间隔(h)",
  source: "资料出处",
  system_code: "系统代号",
  system_label: "所属系统",
  system_name: "系统名称",
};

const PAGE_SIZE = 20;

function cellText(value) {
  if (value === null || value === undefined || value === "") return "";
  return String(value);
}

export default function DatabaseBrowser({ baseURL, onClose }) {
  const [schema, setSchema] = useState("");
  const [datasets, setDatasets] = useState({});
  const [counts, setCounts] = useState({});
  const [current, setCurrent] = useState("equipment");
  const [rows, setRows] = useState([]);
  const [tab, setTab] = useState("data");
  const [keyword, setKeyword] = useState("");
  const [page, setPage] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const readJson = async (res) => {
    const text = await res.text();
    try {
      return JSON.parse(text);
    } catch {
      const head = text.replace(/\s+/g, " ").slice(0, 60);
      throw new Error(
        res.ok
          ? `接口返回的不是 JSON：${head}`
          : `后端未就绪（HTTP ${res.status}）：${head}`
      );
    }
  };


  useEffect(() => {
    let aborted = false;
    const load = async () => {
      try {
        const [schemaRes, statusRes] = await Promise.all([
          fetch(`${baseURL}/equipment/schema`),
          fetch(`${baseURL}/equipment/status`),
        ]);
        if (!schemaRes.ok) throw new Error(`后端未就绪（HTTP ${schemaRes.status}）`);
        const schemaJson = await readJson(schemaRes);
        if (!statusRes.ok) throw new Error(`后端未就绪（HTTP ${statusRes.status}）`);
        const statusJson = await readJson(statusRes);
        if (aborted) return;
        setSchema(schemaJson.schema || "");
        setDatasets(schemaJson.datasets || {});
        setCounts(statusJson.counts || {});
      } catch (err) {
        if (!aborted) setError(`无法读取数据库结构：${err.message}`);
      }
    };
    load();
    return () => {
      aborted = true;
    };
  }, [baseURL]);

  useEffect(() => {
    let aborted = false;
    const load = async () => {
      setLoading(true);
      setError("");
      try {
        const res = await fetch(`${baseURL}/equipment/records/${current}?limit=200`);
        const json = await readJson(res);
        if (!res.ok) throw new Error(typeof json.detail === "string" ? json.detail : "读取失败");
        if (!aborted) {
          setRows(json.records || []);
          setPage(0);
        }
      } catch (err) {
        if (!aborted) {
          setRows([]);
          setError(err.message);
        }
      } finally {
        if (!aborted) setLoading(false);
      }
    };
    load();
    return () => {
      aborted = true;
    };
  }, [baseURL, current]);

  const columns = useMemo(() => {
    const declared = datasets[current];
    if (Array.isArray(declared) && declared.length) return declared;
    return rows.length ? Object.keys(rows[0]) : [];
  }, [datasets, current, rows]);

  const filtered = useMemo(() => {
    const words = keyword.trim().toLowerCase();
    if (!words) return rows;
    return rows.filter((row) =>
      columns.some((column) => String(row[column] ?? "").toLowerCase().includes(words)),
    );
  }, [rows, columns, keyword]);

  const pageCount = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const pageRows = filtered.slice(page * PAGE_SIZE, page * PAGE_SIZE + PAGE_SIZE);
  const viewCount = SYSTEM_KEYS.reduce((sum, key) => sum + (counts[key] || 0), 0);
  const countOf = (key) => (key === "v_system_faults" ? viewCount : counts[key]);

  const selectTable = (key) => {
    setCurrent(key);
    setTab("data");
    setKeyword("");
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-3" role="dialog" aria-modal="true" aria-label="数据库总览">
      <div className="w-full max-w-6xl max-h-[92vh] flex flex-col rounded-2xl border border-white/15 bg-[#041527] text-gray-200 overflow-hidden">
        <div className="flex items-center justify-between gap-3 px-5 py-3 border-b border-white/10">
          <div className="flex items-center gap-3">
            <h2 className="text-base font-semibold">数据库总览</h2>
            <span className="text-xs text-gray-500">{ORDER.length} 张表 · 只读</span>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setTab("data")}
              className={`px-3 py-1 rounded-md text-xs border ${tab === "data" ? "border-teal-400 text-teal-300 bg-teal-500/10" : "border-white/15 text-gray-400"}`}
            >
              表内容
            </button>
            <button
              type="button"
              onClick={() => setTab("schema")}
              className={`px-3 py-1 rounded-md text-xs border ${tab === "schema" ? "border-teal-400 text-teal-300 bg-teal-500/10" : "border-white/15 text-gray-400"}`}
            >
              表结构
            </button>
            <button type="button" onClick={onClose} className="px-3 py-1 rounded-lg border border-white/20 text-xs">
              关闭
            </button>
          </div>
        </div>

        {error && <p role="alert" className="px-5 py-2 text-xs text-rose-300">{error}</p>}

        <div className="flex flex-1 min-h-0">
          <aside className="w-44 shrink-0 border-r border-white/10 overflow-auto">
            {ORDER.map((key) => (
              <button
                type="button"
                key={key}
                onClick={() => selectTable(key)}
                className={`w-full text-left px-4 py-2 text-xs border-b border-white/5 ${current === key ? "bg-teal-500/15 text-teal-200" : "text-gray-400 hover:bg-white/5"}`}
              >
                <span className="block truncate">{LABELS[key] || key}</span>
                <span className="block text-[10px] text-gray-500 mt-0.5">{key} · {countOf(key) ?? "—"} 行</span>
              </button>
            ))}
          </aside>

          <section className="flex-1 min-w-0 flex flex-col">
            {tab === "data" ? (
              <>
                <div className="flex items-center gap-3 flex-wrap px-4 py-2 border-b border-white/10">
                  <span className="text-sm">{LABELS[current] || current}</span>
                  <span className="text-xs text-gray-500">共 {filtered.length} 行{keyword ? `（已筛选，原 ${rows.length} 行）` : ""}</span>
                  <input
                    value={keyword}
                    onChange={(event) => {
                      setKeyword(event.target.value);
                      setPage(0);
                    }}
                    placeholder="在本表内搜索…"
                    className="ml-auto w-48 rounded-lg border border-white/15 bg-black/20 px-2 py-1 text-xs"
                  />
                  <div className="flex items-center gap-2 text-xs text-gray-400">
                    <button type="button" disabled={page === 0} onClick={() => setPage((value) => Math.max(0, value - 1))} className="px-2 py-0.5 border border-white/15 rounded disabled:opacity-40">上一页</button>
                    <span>{page + 1} / {pageCount}</span>
                    <button type="button" disabled={page + 1 >= pageCount} onClick={() => setPage((value) => Math.min(pageCount - 1, value + 1))} className="px-2 py-0.5 border border-white/15 rounded disabled:opacity-40">下一页</button>
                  </div>
                </div>
                <div className="flex-1 min-h-0 overflow-auto">
                  {loading ? (
                    <p className="py-10 text-center text-xs text-gray-500">读取中…</p>
                  ) : pageRows.length ? (
                    <table className="min-w-full text-xs">
                      <thead className="sticky top-0 bg-[#041527] z-10">
                        <tr>
                          {columns.map((column) => (
                            <th key={column} title={column} className="whitespace-nowrap px-2 py-2 text-left font-medium text-teal-300 border-b border-white/15">
                              {FIELD_LABELS[column] || column}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {pageRows.map((row) => (
                          <tr key={row.id ?? `${row.record_id}-${row.component}`} className="odd:bg-white/[0.02]">
                            {columns.map((column) => {
                              const text = cellText(row[column]);
                              return (
                                <td key={column} title={text} className="px-2 py-1.5 align-top border-b border-white/5 max-w-[16rem]">
                                  <span className="block truncate">{text || <span className="text-gray-600">空</span>}</span>
                                </td>
                              );
                            })}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  ) : (
                    <p className="py-10 text-center text-xs text-gray-500">此表暂无记录</p>
                  )}
                </div>
              </>
            ) : (
              <div className="flex-1 min-h-0 overflow-auto p-4">
                <p className="text-xs text-gray-400 mb-2">全部 13 张表与 1 个视图的建表语句（只读，字段顺序与约束即是实际结构）：</p>
                <pre className="whitespace-pre text-[11px] leading-relaxed text-gray-300">{schema}</pre>
              </div>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}
