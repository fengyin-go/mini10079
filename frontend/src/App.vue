<template>
  <div class="app-shell">
    <aside class="app-side">
      <h1 class="app-title">专利申请材料分拣台</h1>
      <nav class="nav-list">
        <RouterLink v-for="item in navItems" :key="item.path" :to="item.path" class="nav-item">
          {{ item.label }}
        </RouterLink>
      </nav>
    </aside>
    <main class="app-main">
      <header class="app-head">
        <span class="head-desc">本地文本分类模型根据标注样本判断申请材料的技术领域与审查重点，低置信度预测交给代理师复核。</span>
      </header>
      <RouterView :key="$route.path" />
    </main>
  </div>
</template>

<script setup lang="ts">
const navItems = [{ label: "运营概览", path: "/" }, { label: "申请案", path: "/case" }, { label: "技术领域", path: "/domain" }, { label: "模型版本", path: "/model" }, { label: "标注样本", path: "/labelsample" }, { label: "预测记录", path: "/predict" }, { label: "相近申请", path: "/similar" }, { label: "代理师复核", path: "/review" }, { label: "兜底规则", path: "/fallback" }, { label: "置信度记录", path: "/confidence" }, { label: "审查建议", path: "/advice" }, { label: "知识条目", path: "/knowledge" }, { label: "反馈回流", path: "/feedback" }, { label: "权利要求", path: "/claim" }, { label: "现有技术", path: "/prior" }, { label: "期限提醒", path: "/deadline" }, { label: "评估批次", path: "/evalbatch" }, { label: "分拣指标", path: "/metric" }, { label: "疑难升级", path: "/escalate" }, { label: "交接签收", path: "/handover" }, { label: "审阅日志", path: "/audit" }]
</script>
