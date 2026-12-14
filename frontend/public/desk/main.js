import { $, api, list, action, notify } from "./client.js";

let selected = null;

function fillLabels(options) {
  if ($("label").options.length) return;
  $("label").replaceChildren(
    new Option("请选择领域", ""),
    ...options.map((name) => new Option(name, name)),
  );
}

function renderSimilar(rows) {
  const nodes = (rows || []).map((row) => {
    const item = document.createElement("li");
    const percent = Math.round(Number(row["相似度"] || 0) * 100);
    item.textContent =
      `第 ${row["排序位次"]} 位 · ${row["命中领域"]} · 相似度 ${percent}% · 参照 ${row["参照申请"]} · ${row["备注"]}`;
    return item;
  });
  if (!nodes.length) {
    const empty = document.createElement("li");
    empty.textContent = "没有相似度达标的相近申请，这条只能靠代理师判断";
    nodes.push(empty);
  }
  $("similar").replaceChildren(...nodes);
}

function select(bundle) {
  const predict = bundle.predict || {};
  const confidence = bundle.confidence || {};
  const review = bundle.review || null;
  selected = predict.id;
  $("result").hidden = false;
  $("prediction").textContent = predict["预测领域"]
    ? `分类器给出领域：${predict["预测领域"]}`
    : "分类器没有给出可信领域，已转代理师复核";
  $("confidence").textContent =
    `置信度 ${predict["置信度"]} · 阈值口径 ${confidence["阈值口径"]} · ` +
    `${confidence["是否转人工"] === "是" ? "转人工复核" : "待代理师确认"}`;
  renderSimilar(bundle.similar);
  $("label").value = review?.["复核结论"] || predict["预测领域"] || "";
  $("reflow").textContent = review
    ? `复核单 ${review["复核单号"]}：${review["status"]}。复核结论会写成一条标注样本，下一次预测会检索到它。`
    : "这条预测没有待处理的复核单。";
}

async function refresh() {
  const data = await api("/api/triage/recent");
  fillLabels(data.labels || []);
  $("threshold").textContent = `当前生效阈值 ${data.threshold}`;
  list(
    data.items,
    (el, bundle) => {
      const predict = bundle.predict || {};
      const text = document.createElement("p");
      text.textContent =
        `${predict["申请编号"]} · ${predict["预测领域"] || "待代理师判断"} · 置信度 ${predict["置信度"]}`;
      const open = document.createElement("button");
      open.className = "secondary";
      open.textContent = bundle.review
        ? `查看复核 · ${bundle.review["status"]}`
        : `查看 · ${predict["status"]}`;
      open.onclick = () => select(bundle);
      el.append(text, open);
    },
    "尚无预测记录。",
  );
}

action($("form"), "submit", async () => {
  const bundle = await api("/api/triage/predict", {
    case_no: $("case").value.trim(),
    operator: $("operator").value.trim(),
  });
  await refresh();
  select(bundle);
  notify(bundle.replayed ? "这件申请案已经分拣过，显示原结果" : "预测已保存");
});

action($("review"), "submit", async () => {
  if (!$("label").value) throw new Error("请选择确认的领域");
  if (!$("reason").value.trim()) throw new Error("请写明复核理由");
  const result = await api(`/api/triage/${selected}/review`, {
    label: $("label").value,
    reason: $("reason").value.trim(),
    reviewer: $("operator").value.trim(),
  });
  await refresh();
  notify(`${result.message}，后续判断将使用这条样本`);
});

refresh().catch((e) => notify(e.message, true));
