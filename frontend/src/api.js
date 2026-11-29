const 基 = "/api";

export async function 取(path) {
  const r = await fetch(基 + path);
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export async function 递(path, body) {
  const r = await fetch(基 + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body ?? {}),
  });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

// 后端失败闭错误体：{"detail":{"码":"HANG_REQUIRED","消息":"...","进程号":"..."}}
// 提取中文文案；非该结构时回退原文。
export function 错文(e) {
  const 原 = String(e?.message || e);
  try {
    const j = JSON.parse(原);
    const d = j.detail;
    if (d && typeof d === "object" && d.消息) return `${d.码 ? d.码 + "｜" : ""}${d.消息}`;
    if (typeof d === "string") return d;
  } catch {
    /* 非 JSON，原样返回 */
  }
  return 原;
}
