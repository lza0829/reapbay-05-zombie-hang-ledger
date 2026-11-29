import React, { useEffect, useState } from "react";
import { 取, 递, 错文 } from "../api.js";
import Table from "../Table.jsx";

function 挂账灯({ 有 }) {
  return <span className={"灯 " + (有 ? "亮" : "灭")}>{有 ? "挂账在" : "无挂账"}</span>;
}

export default function 收尸闸() {
  const [q, setQ] = useState([]);
  const [rp, setRp] = useState([]);
  const [挂, set挂] = useState([]);
  const [err, setErr] = useState("");
  const [拒, set拒] = useState(null);
  const reload = async () => {
    const [队列, 收尸账, 挂账] = await Promise.all([
      取("/收割队列"),
      取("/收尸账"),
      取("/挂账"),
    ]);
    setQ(队列);
    setRp(收尸账);
    set挂(挂账);
    setErr("");
  };
  useEffect(() => {
    reload().catch((e) => setErr(错文(e)));
  }, []);
  const 挂映射 = Object.fromEntries(挂.map((h) => [h.进程号, h]));
  const 收 = async (pid) => {
    set拒(null);
    try {
      await 递("/收尸账/收割", { 僵尸进程号: pid });
    } catch (e) {
      const 文 = 错文(e);
      // 缺证：收尸闸吐 HANG_REQUIRED，中文文案，且不发收号。
      if (文.includes("HANG_REQUIRED")) set拒(文);
      setErr(文);
      return;
    }
    reload();
  };
  return (
    <div>
      <h1 className="题">收尸闸</h1>
      <p className="述">
        收尸闸只核 zh_hang 未收挂账行：缺行即拒（HANG_REQUIRED，中文文案，不发收号）。
        挂账行收割后只标 reaped_at，禁止物理删除。
      </p>
      {拒 && <pre className="码 拒码">{拒}</pre>}
      {err && !拒 && <pre className="码">{err}</pre>}
      <div className="行">
        <button className="次" onClick={() => reload().catch((e) => setErr(错文(e)))}>
          刷新
        </button>
      </div>
      <h2 className="节题">收割队列（挂账灯与核证挂账有无同跳变）</h2>
      <Table
        columns={[
          { key: "编号", title: "编号" },
          { key: "僵尸进程号", title: "僵尸进程号" },
          {
            key: "挂账灯",
            title: "挂账灯",
            render: (r) => <挂账灯 有={Boolean(挂映射[r.僵尸进程号] && !挂映射[r.僵尸进程号].reaped_at)} />,
          },
          {
            key: "挂账号",
            title: "zh- 挂账号",
            render: (r) => 挂映射[r.僵尸进程号]?.挂账号 || "—",
          },
          { key: "入队时", title: "入队时" },
          { key: "状态", title: "状态" },
          {
            key: "操作",
            title: "操作",
            render: (r) =>
              r.状态 === "待收" ? (
                <button className="主钮" onClick={() => 收(r.僵尸进程号)}>
                  收割
                </button>
              ) : (
                "—"
              ),
          },
        ]}
        rows={q}
      />
      <h2 className="节题">zh_hang 挂账表（唯一挂账证据）</h2>
      <Table
        columns={[
          { key: "挂账号", title: "挂账号 zh-" },
          { key: "进程号", title: "进程号" },
          { key: "退出账号", title: "退出账号 EX-" },
          { key: "hung_at", title: "hung_at(纳秒)" },
          {
            key: "reaped_at",
            title: "reaped_at",
            render: (r) => r.reaped_at || <span className="拒">NULL（未收）</span>,
          },
          { key: "收号", title: "回填收号", render: (r) => r.收号 || "—" },
        ]}
        rows={挂}
      />
      <h2 className="节题">收尸账</h2>
      <Table
        columns={[
          { key: "收号", title: "收号" },
          { key: "僵尸进程号", title: "僵尸进程号" },
          { key: "收割方", title: "收割方" },
          { key: "收割时", title: "收割时" },
          { key: "说明", title: "说明", render: (r) => r.说明 || "—" },
        ]}
        rows={rp}
      />
    </div>
  );
}
