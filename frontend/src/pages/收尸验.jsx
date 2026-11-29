import React, { useEffect, useState } from "react";
import { 取, 错文 } from "../api.js";
import Table from "../Table.jsx";

// 差异键回溯：每个差异进程号回到 zh_hang 找挂账行；无行即「缺证」，正是 HANG_REQUIRED 的根因。
function 差异表({ 标题, 键们, 挂映射 }) {
  const 行 = 键们.map((pid) => {
    const h = 挂映射[pid];
    return {
      进程号: pid,
      挂账号: h?.挂账号 || "—",
      退出账号: h?.退出账号 || "—",
      挂账哈希: h ? h.挂账哈希.slice(0, 16) + "…" : "—",
      reaped_at: h?.reaped_at || "NULL",
      结论: h ? "挂账在，查树态/队列" : "zh_hang 缺行 → 收尸闸 HANG_REQUIRED",
    };
  });
  return (
    <>
      <h2 className="节题">{标题}</h2>
      <Table
        columns={[
          { key: "进程号", title: "差异进程号" },
          { key: "挂账号", title: "回溯 zh-" },
          { key: "退出账号", title: "回溯 EX-" },
          { key: "挂账哈希", title: "挂账哈希" },
          { key: "reaped_at", title: "reaped_at" },
          { key: "结论", title: "回溯结论", className: () => "拒" },
        ]}
        rows={行}
        empty="无"
      />
    </>
  );
}

export default function 收尸验() {
  const [v, setV] = useState(null);
  const [挂, set挂] = useState([]);
  const [焦点, set焦点] = useState("");
  const [证, set证] = useState(null);
  const [err, setErr] = useState("");
  const reload = async () => {
    const [校验, 挂账] = await Promise.all([取("/收尸验"), 取("/挂账")]);
    setV(校验);
    set挂(挂账);
  };
  useEffect(() => {
    reload().catch((e) => setErr(错文(e)));
  }, []);
  const 挂映射 = Object.fromEntries(挂.map((h) => [h.进程号, h]));
  const 查证据 = async () => {
    if (!焦点) return;
    try {
      set证(await 取(`/hang/proof/${encodeURIComponent(焦点)}`));
      setErr("");
    } catch (e) {
      setErr(错文(e));
    }
  };
  const 摘要 = v
    ? [
        { 项: "valid", 值: String(v.valid) },
        { 项: "挂账灯", 值: String(v.挂账灯) },
        { 项: "口径", 值: v.口径 },
        { 项: "僵尸数", 值: String(v.僵尸数) },
        { 项: "待收数", 值: String(v.待收数) },
        { 项: "挂账对拍valid", 值: String(v.挂账对拍?.valid) },
      ]
    : [];
  const 幽灵 = (v?.幽灵僵尸无队 || []).map((x) => ({ 进程号: x }));
  const 多队 = (v?.队列无对应僵尸 || []).map((x) => ({ 进程号: x }));
  return (
    <div>
      <h1 className="题">收尸验</h1>
      <p className="述">
        树态/队列同票，再与 zh_hang 挂账对拍：缺挂账僵尸、挂账无对应僵尸、已收未闭环、哈希不符任一即
        valid=false、挂账灯灭。差异键可回溯到具体 zh- 挂账行。
      </p>
      {err && <pre className="码">{err}</pre>}
      <div className="行">
        <input value={焦点} onChange={(e) => set焦点(e.target.value)} placeholder="进程号" />
        <button className="主钮" onClick={查证据}>
          只读证据 /hang/proof/{焦点 || "{pid}"}
        </button>
        <button className="次" onClick={() => reload().catch((e) => setErr(错文(e)))}>
          刷新
        </button>
      </div>
      {证 && (
        <div className="表壳">
          <table className="表">
            <tbody>
              <tr><td>进程号</td><td>{证.进程号}</td></tr>
              <tr><td>树态</td><td>{证.树态 ?? "不在树"}</td></tr>
              <tr><td>挂账有无</td><td>{String(证.挂账有无)}</td></tr>
              <tr><td>valid</td><td className={证.valid ? "通" : "拒"}>{String(证.valid)}</td></tr>
              <tr><td>挂账号 zh-</td><td>{证.挂账?.挂账号 || "—"}</td></tr>
              <tr><td>挂账哈希核验</td><td>{证.哈希核验 ? (证.哈希核验.一致 ? "一致" : "不符") : "—"}</td></tr>
            </tbody>
          </table>
        </div>
      )}
      <h2 className="节题">校验摘要</h2>
      <Table
        columns={[
          { key: "项", title: "项" },
          {
            key: "值",
            title: "值",
            className: (r) =>
              r.项 === "valid" || r.项 === "挂账灯" || r.项 === "挂账对拍valid"
                ? r.值 === "true"
                  ? "通"
                  : "拒"
                : "",
          },
        ]}
        rows={摘要}
        empty="尚未校验"
      />
      <h2 className="节题">幽灵僵尸无队</h2>
      <Table columns={[{ key: "进程号", title: "进程号" }]} rows={幽灵} empty="无" />
      <h2 className="节题">队列无对应僵尸</h2>
      <Table columns={[{ key: "进程号", title: "进程号" }]} rows={多队} empty="无" />
      <差异表 标题="缺挂账僵尸（回溯 zh-）" 键们={v?.挂账对拍?.缺挂账僵尸 || []} 挂映射={挂映射} />
      <差异表 标题="挂账无对应僵尸（回溯 zh-）" 键们={v?.挂账对拍?.挂账无对应僵尸 || []} 挂映射={挂映射} />
      <差异表 标题="已收未闭环（回溯 zh-）" 键们={v?.挂账对拍?.已收未闭环 || []} 挂映射={挂映射} />
      <差异表 标题="挂账哈希不符（回溯 zh-）" 键们={v?.挂账对拍?.挂账哈希不符 || []} 挂映射={挂映射} />
    </div>
  );
}
