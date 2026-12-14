<template>
  <section class="page" :data-module="meta.key">
    <header class="page-head">
      <div>
        <h2>{{ meta.name }}</h2>
        <p class="page-desc">{{ meta.desc }}</p>
      </div>
      <div class="page-actions">
        <label class="filter-item">
          <span>经办人</span>
          <input v-model="operator" data-testid="operator" placeholder="例如：周敏" />
        </label>
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">
          登记{{ meta.entity }}
        </button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">
          导出{{ meta.name }}清单
        </button>
      </div>
    </header>

    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>

    <p class="status-legend">
      <span v-for="item in statusSummary" :key="item.status" class="legend-item">
        {{ item.status }}：{{ item.count }}
      </span>
    </p>

    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <div class="table-scroll"><table class="data-table">
      <thead>
        <tr>
          <th v-for="column in meta.fields" :key="column">{{ column }}</th>
          <th>当前状态</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`" :data-status="String(row.status)">
          <td v-for="column in meta.fields" :key="column">{{ row[column] ?? '—' }}</td>
          <td>{{ row.status }}</td>
          <td class="row-actions">
            <button
              v-for="action in meta.actions"
              :key="action"
              class="link"
              type="button"
              :data-testid="`action-${row.id}-${action}`"
              @click="openAction(row, action)"
            >
              {{ action }}
            </button>
            <button class="link" type="button" :data-testid="`detail-${row.id}`" @click="openDetail(row)">
              关联与回执
            </button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="meta.fields.length + 2" class="empty-state">
            暂无{{ meta.name }}数据，可先登记{{ meta.entity }}
          </td>
        </tr>
      </tbody>
    </table></div>

    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记{{ meta.entity }}</h3>
        <label v-for="field in meta.fields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" :required="meta.fields.slice(0, 3).includes(field)" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <div v-if="acting" class="modal-backdrop" data-testid="action-modal">
      <form class="modal" @submit.prevent="runAction">
        <h3>{{ acting.action }} · {{ meta.entity }} {{ acting.row.id }}</h3>
        <p class="page-desc">当前状态：{{ acting.row.status }}；第 {{ acting.row.version ?? 1 }} 版</p>
        <label class="create-field">
          <span>备注（写明原因或结论）</span>
          <input v-model="remark" data-testid="action-remark" placeholder="例如：改判为 机械结构" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="acting = null">取消</button>
          <button class="btn primary" data-testid="submit-action" type="submit" :disabled="running">
            {{ running ? '提交中…' : '确认执行' }}
          </button>
        </div>
      </form>
    </div>

    <div v-if="detail" class="modal-backdrop" data-testid="detail-modal">
      <div class="modal">
        <h3>{{ meta.entity }} {{ detail.id }} 的关联单据与回执</h3>
        <ul class="link-list">
          <li v-for="item in related" :key="`${item.module}-${item.id}`">
            {{ item.label }} · {{ item.module }} {{ item.id }} · {{ item.status }} · {{ item.value }}
          </li>
          <li v-if="!related.length">没有关联单据</li>
        </ul>
        <ul class="link-list">
          <li v-for="item in receipts" :key="item.key">
            {{ item.action }} · {{ item.operator || '未署名' }} · {{ item.created_at }}
          </li>
          <li v-if="!receipts.length">还没有操作回执</li>
        </ul>
        <div class="page-actions">
          <button class="btn" type="button" @click="closeDetail">关闭</button>
        </div>
      </div>
    </div>

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="notice" class="hint-text">{{ notice }}</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { useWorkbench } from '@/composables/useWorkbench'

const props = defineProps<{ moduleKey: string }>()
const {
  meta,
  rows,
  total,
  errorMessage,
  notice,
  filters,
  filterFields,
  showCreate,
  creating,
  createValues,
  acting,
  remark,
  operator,
  running,
  detail,
  related,
  receipts,
  stats,
  statusSummary,
  reload,
  resetFilters,
  exportRows,
  openCreate,
  submitCreate,
  openAction,
  submitAction,
  openDetail,
  closeDetail,
} = useWorkbench(props.moduleKey)

// 动作确认统一走 runAction，模板与后续抽出的入口共用同一个提交口。
const runAction = submitAction
</script>
