import { computed, onMounted, ref } from 'vue'

import {
  createEntry,
  downloadEntries,
  listEntries,
  loadReceipts,
  loadRelated,
  moduleMeta,
  runAction as applyAction,
} from '@/api/backend-service'
import type { EntryRow, ReceiptRow, RelatedRow } from '@/data/types'

/** 工作台的列表、登记、动作、关联单据与回执状态；页面只负责把这些状态画出来。 */
export function useWorkbench(moduleKey: string) {
  const meta = moduleMeta(moduleKey)
  const rows = ref<EntryRow[]>([])
  const total = ref(0)
  const errorMessage = ref('')
  const notice = ref('')
  const filters = ref<Record<string, string>>({})
  const filterFields = meta.fields.slice(0, 3)
  const showCreate = ref(false)
  const creating = ref(false)
  const createValues = ref<Record<string, string>>({})
  const acting = ref<{ row: EntryRow; action: string; requestKey: string } | null>(null)
  const remark = ref('')
  const operator = ref('')
  const running = ref(false)
  const detail = ref<EntryRow | null>(null)
  const related = ref<RelatedRow[]>([])
  const receipts = ref<ReceiptRow[]>([])

  const stats = computed(() => [
    { label: meta.metrics[0], value: total.value },
    {
      label: meta.metrics[1],
      value: rows.value.filter((row) => row.status === meta.statuses[1]).length,
    },
    {
      label: meta.metrics[2],
      value: rows.value.filter((row) => row.status === meta.statuses[meta.statuses.length - 1]).length,
    },
  ])
  const statusSummary = computed(() =>
    meta.statuses.map((status) => ({
      status,
      count: rows.value.filter((row) => String(row.status) === status).length,
    })),
  )

  let requestNumber = 0
  async function reload() {
    const current = ++requestNumber
    errorMessage.value = ''
    try {
      const payload = await listEntries(meta.key, filters.value)
      if (current !== requestNumber) return
      rows.value = payload.items
      total.value = payload.total
    } catch (error) {
      if (current === requestNumber) {
        errorMessage.value = error instanceof Error ? error.message : '业务列表读取失败'
      }
    }
  }

  function resetFilters() {
    filters.value = {}
    void reload()
  }

  async function exportRows() {
    errorMessage.value = ''
    try {
      await downloadEntries(meta.key, filters.value)
    } catch (error) {
      errorMessage.value = error instanceof Error ? error.message : '导出失败'
    }
  }

  function openCreate() {
    createValues.value = Object.fromEntries(meta.fields.map((field) => [field, '']))
    errorMessage.value = ''
    notice.value = ''
    showCreate.value = true
  }

  async function submitCreate() {
    creating.value = true
    errorMessage.value = ''
    try {
      const result = await createEntry(meta.key, createValues.value, operator.value)
      if (!result.ok) throw new Error(result.message)
      notice.value = result.message
      showCreate.value = false
      await reload()
    } catch (error) {
      errorMessage.value = error instanceof Error ? error.message : '登记失败'
    } finally {
      creating.value = false
    }
  }

  function openAction(row: EntryRow, action: string) {
    errorMessage.value = ''
    notice.value = ''
    remark.value = ''
    acting.value = {
      row,
      action,
      requestKey: `${meta.key}-${row.id}-${action}-${Date.now()}`,
    }
  }

  async function submitAction() {
    if (!acting.value) return
    running.value = true
    errorMessage.value = ''
    try {
      const result = await applyAction(meta.key, Number(acting.value.row.id), acting.value.action, {
        remark: remark.value,
        operator: operator.value,
        expectedVersion: Number(acting.value.row.version ?? 1),
        requestKey: acting.value.requestKey,
      })
      if (!result.ok) throw new Error(result.message)
      notice.value = result.message
      acting.value = null
      await reload()
    } catch (error) {
      errorMessage.value = error instanceof Error ? error.message : '操作失败'
    } finally {
      running.value = false
    }
  }

  async function openDetail(row: EntryRow) {
    detail.value = row
    related.value = []
    receipts.value = []
    errorMessage.value = ''
    try {
      const [linked, history] = await Promise.all([
        loadRelated(meta.key, Number(row.id)),
        loadReceipts(meta.key, Number(row.id)),
      ])
      related.value = linked
      receipts.value = history
    } catch (error) {
      errorMessage.value = error instanceof Error ? error.message : '关联单据读取失败'
    }
  }

  function closeDetail() {
    detail.value = null
    related.value = []
    receipts.value = []
  }

  onMounted(reload)

  return {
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
  }
}
