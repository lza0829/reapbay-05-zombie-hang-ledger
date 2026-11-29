import React, { useEffect, useState } from "react";
import { 取, 递, 错文 } from "../api.js";
import Table from "../Table.jsx";

// 挂账灯：与收尸验核证里的「挂账有无」同源（都读 zh_hang），同亮同灭。
function 挂账灯({ 有 }) {
  return <span className={"灯 " + (有 ? "亮" : "灭")}>{有 ? "挂账在" : "无挂账"}</span>;
}

export default function 退出账() {
  const [rows, setRows] = useState([]);
  const [挂, set挂] = useState([]);
  const [pid, setPid] = useState("10");
  const [err, setErr] = useState("");
  const reload = async () => {
    // 退出账页：退出账表格与挂账灯、zh- 挂账号并排（按进程号对拍）。
    const [退, 挂账] = await Promise.all([取("/退出账"), 取("/挂账")]);
    setRows(退);
    set挂(挂账);
  };
  useEffect(() => {
    reload().catch((e) => setErr(错文(e)));
  }, []);
  const 挂映射 = Object.fromEntries(挂.map((h) => [h.进程号, h]));
  return (
    <div>
      <h1 className="题">退出账</h1>
      <p className="述">
        标记退出同票写入退出账与 zh_hang 挂账行（表臂唯一证据）。挂账灯与收尸验核证的挂账有无同跳变；
        退出账不含 zombie_seal/hang_hash，避免双写破臂。
      </p>
      {err && <pre className="码">{err}</pre>}
      <div className="行">
        <input value={pid} onChange={(e) => setPid(e.target.value)} placeholder="进程号" />
        <button
          className="主钮"
          onClick={() =>
            递("/退出账/标记", { 进程号: pid, 退出码: 0 })
              .then(reload)
              .catch((e) => setErr(错文(e)))
          }
        >
          标记退出
        </button>
        <button className="次" onClick={() => reload().catch((e) => setErr(错文(e)))}>
          刷新
        </button>
      </div>
      <Table
        columns={[
          { key: "账号", title: "退出账号 EX-" },
          { key: "进程号", title: "进程号" },
          { key: "退出码", title: "退出码" },
          { key: "退出时", title: "退出时" },
          {
            key: "挂账灯",
            title: "挂账灯",
            render: (r) => <挂账灯 有={Boolean(挂映射[r.进程号])} />,
          },
          {
            key: "挂账号",
            title: "挂账号 zh-",
            render: (r) => 挂映射[r.进程号]?.挂账号 || "—",
          },
          {
            key: "挂账哈希",
            title: "挂账哈希",
            render: (r) =>
              挂映射[r.进程号] ? (
                <span title={挂映射[r.进程号].挂账哈希}>
                  {挂映射[r.进程号].挂账哈希.slice(0, 12)}…
                </span>
              ) : (
                "—"
              ),
          },
          {
            key: "reaped_at",
            title: "收割标记",
            render: (r) =>
              挂映射[r.进程号]?.reaped_at ? (
                <span className="收">已收 {挂映射[r.进程号].收号}</span>
              ) : (
                <span className="跑">未收</span>
              ),
          },
        ]}
        rows={rows}
      />
    </div>
  );
}
