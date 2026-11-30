<template>
  <div class="pl-page">
    <!-- 工具栏 -->
    <div class="pl-toolbar">
      <div class="pl-toolbar-left">
        <a-input-search
          v-model:value="keyword"
          :placeholder="`搜索${scopeTitle}料号 / 名称`"
          style="width: 320px"
          allow-clear
          @search="load"
        />
      </div>
      <div class="pl-toolbar-right">
        <a-button type="primary" @click="openCreate">
          <plus-outlined /> {{ createLabel }}
        </a-button>
      </div>
    </div>

    <!-- 料号清单 -->
    <a-table
      :data-source="rows"
      :loading="loading"
      row-key="oid"
      size="middle"
      scroll-x="max-content"
      :pagination="{ pageSize: 20, showSizeChanger: false, showTotal: (t) => `共 ${t} 条` }"
    >
      <a-table-column title="料号" data-index="number" :width="220">
        <template #default="{ record }">
          <a v-if="record.number" class="pl-link" @click="openDetail(record)">{{ record.number }}</a>
          <span v-else style="color:#bfbfbf">-</span>
        </template>
      </a-table-column>
      <a-table-column title="名称" data-index="name" :width="200" />
      <a-table-column title="类型" data-index="typeDefinitionCode" :width="130">
        <template #default="{ record }">{{ typeName(record.typeDefinitionCode) }}</template>
      </a-table-column>
      <!-- 料号版本 / 图纸版本：2026-11-30 用户要求企业页直接看到版本（图纸改版后一眼能看出改到哪一版） -->
      <a-table-column title="料号版本" key="partVersion" :width="110">
        <template #default="{ record }">
          <a-tag v-if="record.displayVersion" color="blue" size="small">{{ record.displayVersion }}</a-tag>
          <span v-else style="color:#bfbfbf">-</span>
        </template>
      </a-table-column>
      <a-table-column title="图纸版本" key="drawingVersion" :width="130">
        <template #default="{ record }">
          <a-tooltip v-if="record.drawingVersion" :title="`${record.drawingDocNumber || ''} ${record.drawingDocName || ''}`.trim()">
            <a-tag color="green" size="small">{{ record.drawingVersion }}</a-tag>
          </a-tooltip>
          <span v-else style="color:#bfbfbf">未关联</span>
        </template>
      </a-table-column>
      <a-table-column title="创建时间" data-index="createdAt" :width="160">
        <template #default="{ record }">{{ fmt(record.createdAt) }}</template>
      </a-table-column>
      <a-table-column title="操作" key="actions" :width="130" fixed="right">
        <template #default="{ record }">
          <PartRowActionMenu :record="record" :show-download="false" move-mode="category" @success="load" />
        </template>
      </a-table-column>
    </a-table>

    <!-- 新建料号弹窗 -->
    <a-modal
      v-model:visible="createVisible"
      :title="createLabel"
      ok-text="创建"
      cancel-text="取消"
      :confirm-loading="saving"
      :ok-button-props="{ disabled: !selectedTypeCode }"
      @ok="confirmCreate"
      @cancel="resetCreate"
      width="640px"
      centered
      wrap-class-name="part-create-modal"
      :body-style="{ maxHeight: 'calc(100vh - 160px)', overflowY: 'auto', padding: '12px 16px 16px' }"
    >
      <!-- 线束：12 类型选择；连接器：成品/半成品/配件 3 大类 → 12 型态（2026-11-28 用户拍板） -->
      <div style="margin-bottom: 8px">
        <a-spin v-if="scope === 'HARNESS'" :spinning="typesLoading" size="small">
          <span style="color: #8c8c8c">料号类型</span>
          <a-select
            v-model:value="selectedTypeCode"
            style="width: 100%; margin-top: 4px"
            placeholder="请选择线束料号类型（按 2026 版编码原则自动编号）"
            :options="typeOptions"
            :disabled="typesLoading"
            :not-found-content="typesLoading ? '类型加载中…' : '暂无可用类型，重开弹窗会重新加载'"
            :list-height="480"
            show-search
            :filter-option="filterTypeOption"
            @change="onTypeChange"
          />
          <div class="pl-type-hint">
            线束料号按各类型的 2026 版线束编码原则自动编号：选类型后自动带出该类型的编码规则，逐段填表即可（编号=只读预览）
          </div>
        </a-spin>
        <template v-else>
          <div style="display:flex; gap:12px">
            <div style="flex:1">
              <span style="color:#8c8c8c">大类</span>
              <a-select
                v-model:value="selectedCategory"
                style="width:100%; margin-top:4px"
                :options="categoryOptions"
                @change="onCategoryChange"
              />
            </div>
            <div style="flex:2">
              <span style="color:#8c8c8c">型态</span>
              <a-select
                v-model:value="selectedTypeCode"
                style="width:100%; margin-top:4px"
                placeholder="请选择型态（针座/胶壳/端子…）"
                :options="connectorTypeOptions"
                :disabled="typesLoading"
                :not-found-content="typesLoading ? '类型加载中…' : '该大类下暂无类型'"
                @change="onTypeChange"
              />
            </div>
          </div>
          <div class="pl-type-hint">
            连接器料号按 3 大类管理：成品（针座/胶壳/端子）、半成品（胶芯/端子PIN/铁壳/卡钩/锁扣/盖子/嵌件）、配件（拉扣/套子）；每型态按 B05 编码原则自动编号
          </div>
        </template>
      </div>

      <!-- 选中类型后亮出该类型绑定的编码原则（2026-11-28 用户反馈：弹窗里看不到编码原则） -->
      <div v-if="selectedTypeCode" style="margin: 0 0 8px 0">
        <a-tag v-if="selectedRuleCode" color="purple">
          编码原则：{{ selectedRuleCode }}<template v-if="selectedRuleName"> · {{ selectedRuleName }}</template>
        </a-tag>
        <a-tag v-else-if="ruleLoading" color="default">编码原则加载中…</a-tag>
        <a-tag v-else color="warning">该类型未绑定编码规则，料号需手工填写</a-tag>
      </div>

      <a-divider v-if="selectedTypeCode" style="margin: 12px 0" />

      <div v-if="selectedTypeCode" style="margin-top: 8px">
        <a-tag color="green" style="margin-bottom: 12px">
          {{ typeName(selectedTypeCode) }} - 创建表单（料号自动生成，只读）
        </a-tag>
        <!-- 所属产品系列：仅成品类型出现（2026-11-30 用户要求：建料号时一次选好，创建完自动挂上） -->
        <div v-if="isFinishedType" style="margin: 0 0 14px 0">
          <div style="color: #8c8c8c">所属产品系列（可选，建议成品建号时就选）</div>
          <a-tree-select
            v-model:value="attachSeriesOid"
            style="width: 100%; margin-top: 4px"
            :tree-data="productTree"
            :loading="productTreeLoading"
            placeholder="不选则先留在企业资源，定稿前在列表行菜单「挂到系列」挂一次"
            allow-clear
            show-search
            tree-node-filter-prop="title"
            tree-default-expand-all
            :dropdown-style="{ maxHeight: '320px', overflow: 'auto' }"
          />
          <div style="color: #8c8c8c; font-size: 12px; margin-top: 4px">
            选了系列/型号：创建即自动挂上，系列页「物料清单」立即可见；企业资源这边照样能查到（列表按类型查全库）。
          </div>
        </div>
        <DynamicForm
          ref="formRef"
          :key="formKey"
          :entity-code="selectedTypeCode"
          operation-code="create"
          fallback-entity-code="PART"
          :context="formContext"
          :current-container-oid="resourceRootOid"
          :type-definition-oid="selectedTypeOid"
          v-model="form"
        />
        <!-- 规格书上传：2026-11-30 用户要求——线束新建料号在表单下方直接上传规格书，
             线束成品必填，其余类型可选；创建后自动生成「规格书」文档挂到本料号 -->
        <div v-if="!isConnector" style="margin-top: 12px">
          <div style="color: #8c8c8c">
            规格书上传
            <a-tag v-if="selectedTypeCode === 'HARNESS_PRODUCT'" color="red" size="small">必填</a-tag>
            <a-tag v-else color="default" size="small">可选</a-tag>
          </div>
          <CKFileUploader
            v-model:value="specFileOid"
            entity-code="DOCUMENT"
            accept=".pdf,.doc,.docx,.xls,.xlsx,.jpg,.jpeg,.png"
            style="margin-top: 4px"
          />
          <div style="color: #8c8c8c; font-size: 12px; margin-top: 4px">
            创建料号时自动生成「规格书」文档并挂到本料号；客户改规格书，后续在料号「关联文档」里直接传新版即可。
          </div>
        </div>
      </div>
      <div v-else style="padding: 24px 0; text-align: center; color: #999">
        <inbox-outlined style="font-size: 32px; color: #d9d9d9; margin-bottom: 8px; display: block" />
        请先选择料号类型，系统将加载对应的创建表单
      </div>
    </a-modal>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { message } from 'ant-design-vue'
import { PlusOutlined, InboxOutlined } from '@ant-design/icons-vue'
import DynamicForm from '@/components/DynamicForm.vue'
import CKFileUploader from '@/components/CKFileUploader.vue'
import PartRowActionMenu from '@/components/PartRowActionMenu.vue'
import {
  getLibraryParts, getLibraryPartsOverview, createPart, getResourceRoot, getProductLineTree, movePart,
  getTypeDefinitionTree, getTypeClassificationLink,
  getClassificationByIdentifier, getTypeNumberRuleLink, getNumberRule,
  getStages, createSoftTypeInstance, createPartDocLink,
} from '@/api'

const props = defineProps({
  /** CONNECTOR = 连接器料号（PART/B05）；HARNESS = 线束料号（12 类型/JDW） */
  scope: { type: String, required: true },
})
const router = useRouter()

/** 连接器 3 大类 → 12 型态（顺序即建料号时的候选顺序） */
const CONNECTOR_GROUPS = [
  { key: 'finished', label: '成品', codes: ['CONN_W', 'CONN_Y', 'CONN_T'] },
  { key: 'semi', label: '半成品', codes: ['CONN_B', 'CONN_P', 'CONN_S', 'CONN_K', 'CONN_M', 'CONN_C', 'CONN_N'] },
  { key: 'accessory', label: '配件', codes: ['CONN_D', 'CONN_U'] },
]
const CONNECTOR_TYPE_CODES = CONNECTOR_GROUPS.flatMap(g => g.codes)

const HARNESS_TYPE_CODES = [
  'HARNESS_PRODUCT', 'HARNESS_SEMI', 'WIRE', 'TERMINAL_PURCH', 'HOUSING_PURCH',
  'HEADER_PURCH', 'CONNECTOR_PURCH', 'SLEEVE', 'ELEC_COMPONENT', 'TOOLING', 'RESIN', 'AUX_MATERIAL',
]
const TYPE_NAME_MAP = {
  PART: '连接器（历史）',
  CONN_W: '针座', CONN_Y: '胶壳', CONN_T: '端子', CONN_B: '胶芯', CONN_P: '端子PIN',
  CONN_S: '铁壳', CONN_K: '卡钩', CONN_M: '锁扣', CONN_C: '盖子', CONN_N: '嵌件',
  CONN_D: '拉扣', CONN_U: '套子',
  HARNESS_PRODUCT: '线束成品',
  HARNESS_SEMI: '线束半成品',
  WIRE: '线材',
  TERMINAL_PURCH: '端子（外购）',
  HOUSING_PURCH: '胶壳（外购）',
  HEADER_PURCH: '针座（外购）',
  CONNECTOR_PURCH: '连接器（外购）',
  SLEEVE: '套管',
  ELEC_COMPONENT: '电子元器件',
  TOOLING: '刀模治具',
  RESIN: '胶料',
  AUX_MATERIAL: '辅料',
  ELECTRONIC: '电子元器件',
}
const typeName = (code) => TYPE_NAME_MAP[code] || code || '-'

const isConnector = computed(() => props.scope === 'CONNECTOR')
const scopeTitle = computed(() => (isConnector.value ? '连接器' : '线束'))
const createLabel = computed(() => (isConnector.value ? '新建连接器料号' : '新建线束料号'))
/** 清单查询的类型集合：连接器=历史 PART + 12 个型态类型；线束=12 软类型 */
const listTypeCodes = computed(() => (isConnector.value ? ['PART', ...CONNECTOR_TYPE_CODES] : HARNESS_TYPE_CODES))

// ==================== 清单 ====================
const rows = ref([])
const loading = ref(false)
const keyword = ref('')

async function load() {
  loading.value = true
  try {
    // 带版本概况的清单（料号版本/图纸版本）；接口不可用时回退旧清单，列表不至于空
    let res
    try {
      res = await getLibraryPartsOverview(listTypeCodes.value.join(','), keyword.value?.trim() || '')
    } catch {
      res = null
    }
    if (!res || res?.code !== 200) {
      res = await getLibraryParts(listTypeCodes.value.join(','), keyword.value?.trim() || '')
    }
    rows.value = res?.code === 200 ? (res.data || []) : []
  } catch {
    rows.value = []
  } finally {
    loading.value = false
  }
}

function openDetail(record) {
  // 详情路由是 /part/:oid（MainLayout 子路由），别写成 /product/part/——那样匹配不到路由，点了没反应
  router.push(`/part/${record.oid}`)
}

function fmt(str) {
  if (!str) return '-'
  return String(str).replace('T', ' ').substring(0, 19)
}

// ==================== 容器 / 分类 / 类型 ====================
const resourceRootOid = ref('')
const typeOptions = ref([])
const typeTreePartChildren = ref([]) // PART 节点下全部子类型（含线束 12 类）
const connectorClsOid = ref('')
const typesLoading = ref(false)
const typesLoaded = ref(false)
// 线束：选中类型绑定的编码原则（规则 code + 名称），2026-11-28 用户要求弹窗里能看到编码原则
const ruleLoading = ref(false)
const selectedRuleCode = ref('')
const selectedRuleName = ref('')

/** 只加载类型树（企业资源根/分类缺失不影响类型下拉） */
async function loadTypes() {
  if (typesLoading.value) return
  typesLoading.value = true
  try {
    const res = await getTypeDefinitionTree()
    const tree = Array.isArray(res?.data) ? res.data : (res?.data ? [res.data] : [])
    const partNode = findNodeByCode(tree, 'PART')
    const children = partNode?.children || []
    typeTreePartChildren.value = children
    if (isConnector.value) {
      // 连接器：12 个型态类型（挂 PART 下）
      typeOptions.value = children
        .filter(c => CONNECTOR_TYPE_CODES.includes(c.code))
        .map(c => ({ label: c.name || c.code, value: c.code, oid: c.oid }))
    } else {
      // 线束：按编码原则顺序（C成品/S半成品/W线材/T端子/H胶壳/Z针座/L连接器/G套管/E元器件/K刀模/P胶料/F辅料）排，
      // 不再跟类型树顺序（树顺序会把常用「线材/刀模」压到下拉最底、首屏看不到，2026-11-30 用户反馈「乱」）
      typeOptions.value = children
        .filter(c => HARNESS_TYPE_CODES.includes(c.code))
        .sort((a, b) => HARNESS_TYPE_CODES.indexOf(a.code) - HARNESS_TYPE_CODES.indexOf(b.code))
        .map(c => ({ label: `${c.name || c.code}（${c.code}）`, value: c.code, oid: c.oid }))
    }
    typesLoaded.value = true
  } catch { /* 类型树加载失败时弹窗内无类型可选，openCreate 会重试 */ } finally {
    typesLoading.value = false
  }
}

/** 弹窗打开时兜底：类型还没到就重拉一次（用户点得快时不会看到空下拉） */
async function ensureTypes() {
  if (typesLoaded.value && typeOptions.value.length) return
  await loadTypes()
}

async function loadBase() {
  try {
    const rootRes = await getResourceRoot()
    if (rootRes?.code === 200 && rootRes.data) {
      resourceRootOid.value = rootRes.data.oid || ''
    }
  } catch { /* 企业资源根未初始化时保持空 */ }

  await loadTypes()

  if (isConnector.value) {
    try {
      const clsRes = await getClassificationByIdentifier('jinda-connector')
      if (clsRes?.code === 200 && clsRes.data) connectorClsOid.value = clsRes.data.oid || ''
    } catch { /* 分类缺失时编号不受影响，仅清单归档为空 */ }
  }
}

function findNodeByCode(nodes, code) {
  for (const n of nodes) {
    if (n.code === code) return n
    if (n.children) {
      const f = findNodeByCode(n.children, code)
      if (f) return f
    }
  }
  return null
}

function filterTypeOption(input, option) {
  return (option.label || '').toLowerCase().includes(String(input || '').toLowerCase())
}

// ==================== 新建 ====================
const createVisible = ref(false)
// 连接器：先选大类，再选型态
const selectedCategory = ref('finished')
const categoryOptions = CONNECTOR_GROUPS.map(g => ({ label: g.label, value: g.key }))
const connectorTypeOptions = computed(() => {
  const g = CONNECTOR_GROUPS.find(x => x.key === selectedCategory.value)
  const codes = g ? g.codes : []
  return typeOptions.value.filter(o => codes.includes(o.value))
})

function onCategoryChange() {
  selectedTypeCode.value = ''
  selectedTypeOid.value = ''
  selectedClsOid.value = ''
  selectedRuleCode.value = ''
  selectedRuleName.value = ''
  form.value = { ...form.value, typeDefinitionCode: '' }
}
const saving = ref(false)
const selectedTypeCode = ref('')
const selectedTypeOid = ref('')
const selectedClsOid = ref('')
const formKey = ref(0)
const formRef = ref()
const form = ref({})

// ==================== 所属产品系列（2026-11-30 用户要求：建料号时一次选好，创建完自动挂上） ====================
/** 只有成品挂系列：线束=线束成品；连接器=成品大类（针座/胶壳/端子）。半成品/外购件/原料随成品 BOM 展开，不挂系列。 */
const FINISHED_CONNECTOR_CODES = (CONNECTOR_GROUPS.find(g => g.key === 'finished') || { codes: [] }).codes
const isFinishedType = computed(() => {
  if (!selectedTypeCode.value) return false
  return isConnector.value
    ? FINISHED_CONNECTOR_CODES.includes(selectedTypeCode.value)
    : selectedTypeCode.value === 'HARNESS_PRODUCT'
})

const attachSeriesOid = ref(undefined)
const productTree = ref([])
const productTreeLoading = ref(false)
/** 线束建号时上传的规格书（ckfileOid）—— 线束成品必填；创建后自动生成 DOC_SPEC 并挂料号 */
const specFileOid = ref('')

/** 产品系列/型号树 → tree-select 数据（nodeType 用于提交 containerType） */
function toProductTreeOption(nodes) {
  return (nodes || []).map(n => {
    const name = n.name || n.oid
    // 系列名本身通常已带编号（「客户系列-SM1504」），别拼成「SM1504 客户系列-SM1504」
    const title = n.code && !String(name).includes(n.code) ? `${n.code} ${name}` : name
    return {
      value: n.oid,
      title,
      nodeType: n.nodeType === 'PRODUCT_MODEL' ? 'PRODUCT_MODEL' : 'PRODUCT_LINE',
      children: n.children?.length ? toProductTreeOption(n.children) : undefined,
    }
  })
}

function findProductNodeType(tree, oid) {
  for (const n of tree || []) {
    if (n.value === oid) return n.nodeType
    if (n.children?.length) {
      const hit = findProductNodeType(n.children, oid)
      if (hit) return hit
    }
  }
  return 'PRODUCT_LINE'
}

/** 产品树：每次请求都重拉（与行菜单「挂到系列」口径一致），会话内新建的系列/型号立即可选 */
let productTreeReq = 0
async function ensureProductTree() {
  const req = ++productTreeReq
  productTreeLoading.value = true
  try {
    const res = await getProductLineTree()
    if (req !== productTreeReq) return   // 已有更新的在途请求，丢弃本次结果
    productTree.value = toProductTreeOption(res?.code === 200 ? (res.data || []) : [])
  } catch {
    // 失败保留上次成功加载的树：网络抖动时下拉不闪空（重开/切型态会再拉）
  } finally {
    if (req === productTreeReq) productTreeLoading.value = false
  }
}

/** 建完料号后挂到所选系列/型号：move 接口缺省会补目标容器首阶段（2f66ef0），阶段视图也能看到 */
async function attachToSeries(partOid) {
  if (!partOid || !attachSeriesOid.value) return true
  const res = await movePart(partOid, {
    containerOid: attachSeriesOid.value,
    containerType: findProductNodeType(productTree.value, attachSeriesOid.value),
  })
  return res?.code === 200
}

const formContext = computed(() => ({
  containerType: 'CORP_RESOURCE',
  containerOid: resourceRootOid.value,
}))

function openCreate() {
  createVisible.value = true
  selectedClsOid.value = ''
  selectedRuleCode.value = ''
  selectedRuleName.value = ''
  // 每次打开都清空上次选的系列，避免顺手把料号挂错系列
  attachSeriesOid.value = undefined
  // 规格书每次重开都清空，防止上一单的文件串到下一单
  specFileOid.value = ''
  if (isConnector.value) {
    // 连接器：大类默认成品，型态留空等选；类型树没到就兜底重拉
    selectedCategory.value = 'finished'
    selectedTypeCode.value = ''
    selectedTypeOid.value = ''
    ensureTypes()
  } else {
    selectedTypeCode.value = ''
    selectedTypeOid.value = ''
    // 用户点得快时类型树可能还没回来：打开就兜底重拉一次（不再出现空下拉）
    ensureTypes()
  }
  // 成品类型会用到系列树：先异步预热，选型态时就不等（失败不影响建号）
  ensureProductTree()
  form.value = {
    name: '',
    typeDefinitionCode: selectedTypeCode.value || '',
    description: '',
    containerOid: resourceRootOid.value || '',
    containerType: 'CORP_RESOURCE',
    clsOid: '',
    ckfileOid: '',
    attachmentOid: '',
  }
  formKey.value += 1
}

function onTypeChange(code) {
  const opt = typeOptions.value.find(o => o.value === code)
  selectedTypeOid.value = opt?.oid || ''
  selectedClsOid.value = ''
  selectedRuleCode.value = ''
  selectedRuleName.value = ''
  if (!code) return
  // 线束类型：分类取「类型-分类绑定」（setup-jinda-harness 已为 12 类型绑定）
  if (opt?.oid) {
    getTypeClassificationLink(opt.oid).then(res => {
      if (res?.code === 200 && res.data?.classificationOid) {
        selectedClsOid.value = res.data.classificationOid
      }
    }).catch(() => {})
    // 编码原则：类型绑定的编号规则（弹窗里直接亮出来，不用翻后台）
    ruleLoading.value = true
    getTypeNumberRuleLink(opt.oid).then(res => {
      const link = res?.data || res
      if (res?.code === 200 || link?.numberRuleCode) {
        selectedRuleCode.value = link?.numberRuleCode || ''
        selectedRuleName.value = link?.ruleName || ''
        // 规则名不在 link 里，补查一次规则详情（只用来把编码原则显示成人话）
        if (selectedRuleCode.value) {
          getNumberRule(selectedRuleCode.value).then(r2 => {
            const rule = r2?.data || r2
            if (rule?.name) selectedRuleName.value = rule.name
          }).catch(() => {})
        }
      }
    }).catch(() => { /* 未绑定规则时提示手工填写 */ }).finally(() => {
      ruleLoading.value = false
    })
  }
  // 成品类型才出现「所属产品系列」：选到成品时补拉一次系列树（打开弹窗时预热失败也能补上）
  if (isFinishedType.value) ensureProductTree()
}

function resetCreate() {
  selectedTypeCode.value = ''
  selectedTypeOid.value = ''
  selectedClsOid.value = ''
  attachSeriesOid.value = undefined
  specFileOid.value = ''
  form.value = {}
}

/** 建完料号后把规格书落成 DOC_SPEC 文档并挂到料号（说明文档）。
 *  容器：选了系列 → 该系列；没选 → 技术文档知识库（阶段取容器首阶段，新口径即「立项」）。 */
async function createSpecDoc(partOid, partNumber) {
  if (!specFileOid.value) return true
  const TECH_DOC_CONTAINER = '8522eaff-53bd-4503-aa5a-6f02159037c1'
  const containerOid = attachSeriesOid.value || TECH_DOC_CONTAINER
  const containerType = attachSeriesOid.value
    ? findProductNodeType(productTree.value, attachSeriesOid.value)
    : 'CORP_RESOURCE'
  let stageOid = null
  try {
    const r = await getStages(containerOid)
    const list = r?.code === 200 ? (r.data || []) : []
    stageOid = list[0]?.oid || null
  } catch {
    stageOid = null
  }
  if (!stageOid) return false
  try {
    const res = await createSoftTypeInstance({
      name: `规格书-${partNumber || '新料号'}`,
      typeDefinitionCode: 'DOC_SPEC',
      containerOid,
      containerType,
      ownerOid: containerOid,
      stageOid,
      folderOid: null,
      ckfileOid: specFileOid.value,
      description: '线束料号建号时上传的规格书（自动生成）',
    })
    if (res?.code !== 200) return false
    const doc = res.data || {}
    if (!doc.oid) return false
    const link = await createPartDocLink({ partOid, docMasterOid: doc.oid, linkType: 'DESCRIBES' })
    return link?.code === 200
  } catch {
    return false
  }
}

async function confirmCreate() {
  if (!form.value.name?.trim()) { message.warning('请输入零组件名称'); return }
  // 线束成品：规格书必填（2026-11-30 用户要求），其余线束类型可选
  if (!isConnector.value && selectedTypeCode.value === 'HARNESS_PRODUCT' && !specFileOid.value) {
    message.warning('线束成品必须上传规格书（在表单下方「规格书上传」处上传）')
    return
  }
  // 与系列/型号新建同口径：提交前跑 DynamicForm 必填校验（B05 六字段等），一次列全
  if (formRef.value?.validate) {
    const errors = formRef.value.validate() || []
    if (errors.length) { message.warning(errors.join('；')); return }
  }
  saving.value = true
  try {
    const payload = { ...form.value }
    if (formRef.value) {
      const clsIbaFieldNames = formRef.value.getClsIbaFieldNames?.() || []
      clsIbaFieldNames.forEach(k => delete payload[k])
      const clsIbaValues = formRef.value.getClsIbaValues?.() || {}
      if (Object.keys(clsIbaValues).length > 0) payload.clsIbaValues = clsIbaValues
    }
    payload.typeDefinitionCode = selectedTypeCode.value
    payload.containerOid = resourceRootOid.value || null
    payload.containerType = 'CORP_RESOURCE'
    payload.clsOid = selectedClsOid.value || null
    ;['clsOid', 'stageOid', 'folderOid', 'containerOid', 'ckfileOid', 'attachmentOid'].forEach(k => {
      if (payload[k] != null && String(payload[k]).trim() === '') payload[k] = null
    })
    const res = await createPart(payload)
    if (res?.code === 200) {
      const created = res.data || {}
      const wantSeries = !!attachSeriesOid.value
      let attached = false
      if (wantSeries && created.oid) {
        try {
          attached = await attachToSeries(created.oid)
        } catch {
          attached = false
        }
      }
      const label = created.number || created.name || ''
      // 规格书：有文件才建文档；失败不吞建号结果，只提醒
      let specOk = true
      if (specFileOid.value && created.oid) {
        specOk = await createSpecDoc(created.oid, created.number)
      }
      if (attached) {
        message.success(`料号创建成功并已挂到所选系列：${label}${specFileOid.value && specOk ? '，规格书已挂上' : ''}`)
      } else if (wantSeries) {
        // 料号已经建出来了，别因为挂系列失败让用户以为没建成
        message.warning(`料号已创建：${label}；但挂到系列失败，请在列表行菜单「挂到系列」重试`)
      } else {
        message.success(`料号创建成功：${label}${specFileOid.value && specOk ? '，规格书已挂上' : ''}`)
      }
      if (specFileOid.value && !specOk) {
        message.warning('规格书文档创建失败，请稍后在料号「关联文档」里补传')
      }
      createVisible.value = false
      resetCreate()
      load()
    }
  } catch (e) {
    message.error(e?.response?.data?.message || '新建料号失败')
  } finally {
    saving.value = false
  }
}

onMounted(() => {
  load()
  loadBase()
})
</script>

<style scoped>
.pl-page {
  padding: 4px 0;
}
.pl-toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}
.pl-toolbar-left {
  display: flex;
  gap: 8px;
}
.pl-link {
  color: #1677ff;
  cursor: pointer;
}
.pl-fixed-type {
  width: 100%;
  margin-top: 4px;
  padding: 8px 12px;
  border: 1px solid #f0f0f0;
  border-radius: 6px;
  background: #fafafa;
  display: flex;
  align-items: center;
  gap: 10px;
}
.pl-fixed-hint {
  color: #8c8c8c;
  font-size: 13px;
}
.pl-type-hint {
  margin-top: 6px;
  color: #8c8c8c;
  font-size: 12px;
  line-height: 1.5;
}
</style>
