<template>
  <div class="pcn-panel">
    <div class="pcn-toolbar">
      <a-input-search
        v-model:value="keyword"
        placeholder="搜索 PCN 编号 / 标题 / 产品"
        style="width: 280px"
        allow-clear
        @search="load"
      />
      <a-button @click="load"><ReloadOutlined /> 刷新</a-button>
      <span class="pcn-hint">ECN 审批通过后，在「变更通告」详情里点「发布 PCN」生成</span>
      <a-button type="primary" ghost :disabled="!rows.length" @click="exportCsv">
        <template #icon><DownloadOutlined /></template>
        导出 CSV
      </a-button>
    </div>

    <a-table
      :columns="columns"
      :data-source="rows"
      :loading="loading"
      row-key="oid"
      size="small"
      :pagination="{ pageSize: 15, showTotal: (t) => `共 ${t} 份` }"
    >
      <template #bodyCell="{ column, record }">
        <template v-if="column.key === 'code'">
          <a class="pcn-code-link" @click="openDetail(record)">{{ record.code }}</a>
        </template>
        <template v-else-if="column.key === 'changeType'">
          <a-tag v-if="record.changeType" color="geekblue">{{ changeTypeLabel(record.changeType) }}</a-tag>
          <span v-else class="pcn-muted">—</span>
        </template>
        <template v-else-if="column.key === 'effectiveDate'">
          {{ record.effectiveDate || '—' }}
        </template>
        <template v-else-if="column.key === 'status'">
          <a-tag color="green">{{ record.status === 'PUBLISHED' ? '已发布' : (record.status || '—') }}</a-tag>
        </template>
        <template v-else-if="column.key === 'action'">
          <a-button type="link" size="small" @click="openDetail(record)">详情</a-button>
        </template>
      </template>
    </a-table>

    <!-- 详情 -->
    <a-drawer v-model:open="detail.visible" title="PCN 详情" :width="680">
      <a-spin :spinning="detail.loading">
        <template v-if="detail.pcn">
          <a-descriptions :column="2" size="small" bordered>
            <a-descriptions-item label="PCN 编号"><b>{{ detail.pcn.code }}</b></a-descriptions-item>
            <a-descriptions-item label="状态">
              <a-tag color="green">{{ detail.pcn.status === 'PUBLISHED' ? '已发布' : detail.pcn.status }}</a-tag>
            </a-descriptions-item>
            <a-descriptions-item label="标题" :span="2">{{ detail.pcn.name }}</a-descriptions-item>
            <a-descriptions-item label="产品">{{ detail.pcn.productName || '—' }}</a-descriptions-item>
            <a-descriptions-item label="变更类型">
              {{ detail.pcn.changeType ? changeTypeLabel(detail.pcn.changeType) : '—' }}
            </a-descriptions-item>
            <a-descriptions-item label="切换时间（生效）">{{ detail.pcn.effectiveDate || '—' }}</a-descriptions-item>
            <a-descriptions-item label="发布人 / 时间">
              {{ detail.pcn.publishedBy || '—' }} / {{ fmtTime(detail.pcn.publishedAt) }}
            </a-descriptions-item>
            <a-descriptions-item label="来源 ECN" :span="2">{{ detail.pcn.noticeOid }}</a-descriptions-item>
          </a-descriptions>

          <div class="pcn-detail-actions">
            <a-button size="small" @click="exportSingle">
              <template #icon><DownloadOutlined /></template>
              导出本单 CSV（{{ detail.pcn.code }}）
            </a-button>
          </div>

          <a-divider orientation="left">变更摘要</a-divider>
          <p class="pcn-summary">{{ detail.pcn.summary || '—' }}</p>

          <a-divider orientation="left">受影响料号 · 新旧对照（{{ detail.items.length }}）</a-divider>
          <a-table
            :columns="itemColumns"
            :data-source="detail.items"
            :pagination="false"
            row-key="code"
            size="small"
          >
            <template #bodyCell="{ column, record }">
              <template v-if="column.key === 'version'">
                <span class="pcn-version">{{ record.baseVersion || '—' }}</span>
                <ArrowRightOutlined class="pcn-arrow" />
                <span class="pcn-version pcn-version-new">{{ record.resultVersion || '待修订' }}</span>
              </template>
            </template>
          </a-table>
        </template>
      </a-spin>
    </a-drawer>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { message } from 'ant-design-vue'
import { ReloadOutlined, DownloadOutlined, ArrowRightOutlined } from '@ant-design/icons-vue'
import { listPcns, getPcn } from '@/api/index.js'
import { CHANGE_TYPE_LABEL } from '@/utils/changeFlow'

const keyword = ref('')
const rows = ref([])
const loading = ref(false)

const columns = [
  { title: 'PCN 编号', dataIndex: 'code', key: 'code', width: 150 },
  { title: '标题', dataIndex: 'name', key: 'name', ellipsis: true },
  { title: '产品', dataIndex: 'productName', key: 'productName', width: 150, ellipsis: true },
  { title: '变更类型', dataIndex: 'changeType', key: 'changeType', width: 100 },
  { title: '切换时间', dataIndex: 'effectiveDate', key: 'effectiveDate', width: 100 },
  { title: '状态', dataIndex: 'status', key: 'status', width: 80 },
  { title: '发布人', dataIndex: 'publishedBy', key: 'publishedBy', width: 110 },
  { title: '发布时间', dataIndex: 'publishedAt', key: 'publishedAt', width: 150 },
  { title: '操作', key: 'action', width: 70 },
]

const itemColumns = [
  { title: '料号', dataIndex: 'code', key: 'code', width: 160 },
  { title: '名称', dataIndex: 'name', key: 'name', ellipsis: true },
  { title: '版本变化（旧 → 新）', key: 'version', width: 140 },
  { title: '备注', dataIndex: 'note', key: 'note', ellipsis: true },
]

const detail = ref({ visible: false, loading: false, pcn: null, items: [] })

function changeTypeLabel(v) {
  return CHANGE_TYPE_LABEL[v] || v
}

function fmtTime(v) {
  if (!v) return '—'
  return String(v).replace('T', ' ').slice(0, 19)
}

async function load() {
  loading.value = true
  try {
    const res = await listPcns({ keyword: keyword.value || undefined })
    rows.value = res?.code === 200 ? (res.data || []) : []
  } catch {
    rows.value = []
  } finally {
    loading.value = false
  }
}

async function openDetail(record) {
  detail.value = { visible: true, loading: true, pcn: null, items: [] }
  try {
    const res = await getPcn(record.oid)
    if (res?.code === 200 && res.data) {
      detail.value.pcn = res.data.pcn
      detail.value.items = res.data.items || []
    } else {
      message.error(res?.message || '加载详情失败')
    }
  } catch {
    message.error('加载详情失败')
  } finally {
    detail.value.loading = false
  }
}

function csvCell(v) {
  const s = v == null ? '' : String(v)
  return '"' + s.replace(/"/g, '""') + '"'
}

function exportCsv() {
  if (!rows.value.length) return
  const header = ['PCN编号', '标题', '产品', '变更类型', '切换时间', '状态', '发布人', '发布时间', '变更摘要']
  const lines = [header.map(csvCell).join(',')]
  for (const r of rows.value) {
    lines.push([
      r.code, r.name, r.productName, r.changeType ? changeTypeLabel(r.changeType) : '',
      r.effectiveDate, r.status === 'PUBLISHED' ? '已发布' : r.status,
      r.publishedBy, fmtTime(r.publishedAt), r.summary,
    ].map(csvCell).join(','))
  }
  downloadCsv(lines, `PCN清单-${new Date().toISOString().slice(0, 10)}.csv`)
}

/** 单份 PCN 导出：文件名带 PCN 编号，可直接发客户 */
function exportSingle() {
  const p = detail.value.pcn
  if (!p) return
  const lines = []
  lines.push(['津达电子 · 产品变更通知（PCN）'])
  lines.push(['PCN 编号', p.code])
  lines.push(['标题', p.name])
  lines.push(['产品', p.productName || ''])
  lines.push(['变更类型', p.changeType ? changeTypeLabel(p.changeType) : ''])
  lines.push(['切换时间（生效）', p.effectiveDate || ''])
  lines.push(['发布日期', fmtTime(p.publishedAt)])
  lines.push(['变更摘要', p.summary || ''])
  lines.push([])
  lines.push(['料号', '名称', '旧版本', '新版本', '备注'])
  for (const it of detail.value.items) {
    lines.push([it.code, it.name, it.baseVersion || '', it.resultVersion || '待修订', it.note || ''])
  }
  downloadCsv(lines.map((row) => row.map(csvCell).join(',')), `${p.code}-产品变更通知.csv`)
}

function downloadCsv(lines, filename) {
  const blob = new Blob(['\uFEFF' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8;' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = filename
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(a.href)
}

onMounted(load)
</script>

<style scoped>
.pcn-panel {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.pcn-toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.pcn-hint {
  flex: 1;
  min-width: 220px;
  font-size: 12px;
  color: #8c8c8c;
}
.pcn-muted {
  color: #8c8c8c;
}
.pcn-code-link {
  font-weight: 600;
}
.pcn-summary {
  white-space: pre-wrap;
  font-size: 13px;
  color: #262626;
  background: #fafafa;
  border-radius: 6px;
  padding: 10px 12px;
  margin: 0;
}
.pcn-detail-actions {
  display: flex;
  justify-content: flex-end;
  margin: 10px 0 2px;
}
.pcn-arrow {
  margin: 0 6px;
  color: #8c8c8c;
}
.pcn-version-new {
  color: #1677ff;
  font-weight: 600;
}
</style>
