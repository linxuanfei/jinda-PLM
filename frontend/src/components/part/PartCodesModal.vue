<template>
  <a-modal
    v-model:open="open"
    title="料号标签码"
    :footer="null"
    width="620"
    destroy-on-close
  >
    <div v-if="part" class="pcm-root">
      <!-- 料号信息 -->
      <div class="pcm-info">
        <div class="pcm-info-row">
          <span class="pcm-k">内部料号（规格）</span>
          <code class="pcm-v">{{ part.number || '—' }}</code>
        </div>
        <div class="pcm-info-row">
          <span class="pcm-k">客户型号（标签）</span>
          <span class="pcm-v">{{ part.name || '—' }}</span>
        </div>
        <div v-if="part.version" class="pcm-info-row">
          <span class="pcm-k">版本</span>
          <span class="pcm-v">{{ part.version }}</span>
        </div>
      </div>

      <!-- 码内容切换 -->
      <div class="pcm-mode">
        <span class="pcm-k">码内容</span>
        <a-radio-group v-model:value="codeMode" size="small">
          <a-radio-button value="number">内部料号</a-radio-button>
          <a-radio-button value="name">客户型号</a-radio-button>
        </a-radio-group>
      </div>

      <!-- 两个码 -->
      <div class="pcm-cards">
        <div class="pcm-card">
          <div class="pcm-card-title">二维码</div>
          <div class="pcm-canvas-wrap">
            <canvas ref="qrCanvasRef" class="pcm-canvas"></canvas>
          </div>
          <div class="pcm-text">{{ codeText || '—' }}</div>
          <a-button size="small" :disabled="!codeText" @click="downloadQr">
            <template #icon><DownloadOutlined /></template>
            下载 PNG
          </a-button>
        </div>
        <div class="pcm-card">
          <div class="pcm-card-title">条形码（Code128）</div>
          <div class="pcm-canvas-wrap">
            <canvas ref="bcCanvasRef" class="pcm-canvas pcm-canvas-bc"></canvas>
          </div>
          <div class="pcm-text">{{ codeText || '—' }}</div>
          <a-button size="small" :disabled="!codeText" @click="downloadBarcode">
            <template #icon><DownloadOutlined /></template>
            下载 PNG
          </a-button>
        </div>
      </div>

      <!-- 打印 -->
      <div class="pcm-actions">
        <a-button type="primary" :disabled="!codeText" @click="printLabel">
          <template #icon><PrinterOutlined /></template>
          打印标签
        </a-button>
        <span class="pcm-tip">扫码枪可直接读条形码；二维码手机扫出码值文本</span>
      </div>
    </div>
  </a-modal>
</template>

<script setup>
import { ref, computed, watch, nextTick } from 'vue'
import QRCode from 'qrcode'
import JsBarcode from 'jsbarcode'
import { DownloadOutlined, PrinterOutlined } from '@ant-design/icons-vue'

const props = defineProps({
  open: { type: Boolean, default: false },
  part: { type: Object, default: null },
})
const emit = defineEmits(['update:open'])
const open = computed({
  get: () => props.open,
  set: (v) => emit('update:open', v),
})

const qrCanvasRef = ref(null)
const bcCanvasRef = ref(null)
const codeMode = ref('number')

const codeText = computed(() => {
  const p = props.part
  if (!p) return ''
  const raw = codeMode.value === 'name' ? p.name : p.number
  return raw == null ? '' : String(raw).trim()
})

/** 文件名安全化：去掉非法字符 */
function safeName() {
  const t = codeText.value || 'label'
  return t.replace(/[\\/:*?"<>|]/g, '_')
}

function clearCanvas(canvas) {
  if (!canvas) return
  const ctx = canvas.getContext('2d')
  ctx.clearRect(0, 0, canvas.width, canvas.height)
}

/** 渲染两个码（弹窗打开 / 码内容切换时） */
async function renderCodes() {
  await nextTick()
  const qr = qrCanvasRef.value
  const bc = bcCanvasRef.value
  if (!qr || !bc) return
  const text = codeText.value
  if (!text) {
    clearCanvas(qr)
    clearCanvas(bc)
    return
  }
  try {
    await QRCode.toCanvas(qr, text, { width: 176, margin: 1 })
  } catch (e) {
    clearCanvas(qr)
  }
  try {
    JsBarcode(bc, text, { format: 'CODE128', width: 2, height: 56, displayValue: false, margin: 0 })
  } catch (e) {
    clearCanvas(bc)
  }
}

watch([open, codeText], ([isOpen]) => {
  if (!isOpen) return
  // 弹窗内容挂在 Teleport 下，等待一帧再画，避免拿到 0 尺寸 canvas
  nextTick(() => setTimeout(renderCodes, 60))
})

function triggerDownload(url, filename) {
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
}

async function downloadQr() {
  if (!codeText.value) return
  try {
    const url = await QRCode.toDataURL(codeText.value, { width: 400, margin: 2 })
    triggerDownload(url, `${safeName()}-二维码.png`)
  } catch (e) {
    /* 码值超长等异常：静默，按钮禁用态兜底 */
  }
}

function downloadBarcode() {
  if (!codeText.value) return
  const c = document.createElement('canvas')
  c.width = 640
  c.height = 180
  try {
    JsBarcode(c, codeText.value, { format: 'CODE128', width: 3, height: 130, displayValue: false, margin: 10 })
  } catch (e) {
    return
  }
  triggerDownload(c.toDataURL('image/png'), `${safeName()}-条形码.png`)
}

/** 打印标签：新窗口合成一张标签卡（文字 + 双码），交给浏览器打印 */
async function printLabel() {
  if (!codeText.value) return
  let qrUrl = ''
  try {
    qrUrl = await QRCode.toDataURL(codeText.value, { width: 300, margin: 1 })
  } catch (e) {
    return
  }
  const c = document.createElement('canvas')
  c.width = 800
  c.height = 200
  try {
    JsBarcode(c, codeText.value, { format: 'CODE128', width: 3, height: 160, displayValue: false, margin: 12 })
  } catch (e) {
    return
  }
  const bcUrl = c.toDataURL('image/png')
  const p = props.part || {}
  const html = `<!DOCTYPE html><html><head><meta charset="utf-8"><title>料号标签</title>
<style>
  body { font-family: -apple-system, 'PingFang SC', 'Microsoft YaHei', sans-serif; margin: 24px; }
  .card { max-width: 420px; border: 1px solid #d9d9d9; border-radius: 6px; padding: 16px; }
  .brand { font-size: 13px; color: #8c8c8c; }
  .num { font-size: 20px; font-weight: 700; margin: 4px 0 10px; word-break: break-all; }
  .row { display: flex; justify-content: space-between; font-size: 12px; color: #595959; margin-bottom: 4px; }
  .codes { display: flex; gap: 16px; align-items: flex-end; margin-top: 10px; }
  .codes img { display: block; }
  @media print { body { margin: 0; } .card { border: none; } }
</style></head><body>
  <div class="card">
    <div class="brand">津达电子 · PLM</div>
    <div class="num">${(p.number || '').replace(/</g, '&lt;')}</div>
    <div class="row"><span>客户型号：${(p.name || '—').replace(/</g, '&lt;')}</span><span>版本：${(p.version || '—').replace(/</g, '&lt;')}</span></div>
    <div class="codes">
      <img src="${qrUrl}" width="150" height="150" alt="二维码">
      <img src="${bcUrl}" width="300" height="75" alt="条形码">
    </div>
  </div>
<script>window.onload = function () { window.print() }<\/script>
</body></html>`
  const w = window.open('', '_blank', 'width=540,height=560')
  if (!w) return
  w.document.write(html)
  w.document.close()
  w.focus()
}
</script>

<style scoped>
.pcm-root {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.pcm-info {
  border: 1px solid #f0f0f0;
  border-radius: 6px;
  padding: 10px 12px;
  background: #fafafa;
}
.pcm-info-row {
  display: flex;
  gap: 12px;
  line-height: 24px;
}
.pcm-k {
  flex-shrink: 0;
  width: 128px;
  color: #8c8c8c;
  font-size: 12px;
}
.pcm-v {
  color: #262626;
  font-size: 13px;
  word-break: break-all;
}
.pcm-mode {
  display: flex;
  align-items: center;
  gap: 12px;
}
.pcm-cards {
  display: flex;
  gap: 16px;
}
.pcm-card {
  flex: 1;
  border: 1px solid #f0f0f0;
  border-radius: 6px;
  padding: 12px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
}
.pcm-card-title {
  font-size: 12px;
  color: #8c8c8c;
}
.pcm-canvas-wrap {
  height: 176px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #fff;
}
.pcm-canvas {
  background: #fff;
}
.pcm-canvas-bc {
  width: 100%;
}
.pcm-text {
  font-size: 12px;
  color: #262626;
  word-break: break-all;
  text-align: center;
  max-width: 100%;
}
.pcm-actions {
  display: flex;
  align-items: center;
  gap: 12px;
}
.pcm-tip {
  font-size: 12px;
  color: #8c8c8c;
}
</style>
