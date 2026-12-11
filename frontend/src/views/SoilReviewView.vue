<template>
  <section class="page soil-review" data-testid="soil-review">
    <header class="page-head">
      <div>
        <h2>测土筛选与配方采用</h2>
        <p class="page-desc">
          按田块编号 + 采样日期精确定位候选测土，开具施肥岗可追查的配方采用单；
          同名田块、样本和历史用量分别核实，复测冲突先复核。
        </p>
      </div>
    </header>

    <form class="filter-bar" data-testid="candidate-filter" @submit.prevent="runFilter">
      <label class="filter-item">
        <span>田块编号</span>
        <input v-model="fieldCode" data-testid="filter-field-code" placeholder="如 B6" />
      </label>
      <label class="filter-item">
        <span>采样日期</span>
        <input v-model="sampleDate" data-testid="filter-sample-date" type="date" />
      </label>
      <label class="filter-item">
        <span>同名登记 id</span>
        <input v-model="fieldId" data-testid="filter-field-id" placeholder="可选，区分同名田块" />
      </label>
      <button class="btn" data-testid="query-candidates" type="submit" :disabled="loading">查询候选</button>
    </form>

    <p v-if="errorMessage" class="error-text" data-testid="soil-error" role="alert">{{ errorMessage }}</p>

    <template v-if="candidates && candidates.ok">
      <div class="stat-row">
        <article class="stat-card">
          <span class="stat-label">同名田块数</span>
          <strong class="stat-value" data-testid="same-name-count">{{ candidates.同名田块数 }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">候选测土</span>
          <strong class="stat-value" data-testid="candidate-count">{{ candidates.候选测土数 }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">已确认施肥</span>
          <strong class="stat-value">{{ candidates.历史用量.confirmed_count }} 笔</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">待确认结果未知</span>
          <strong class="stat-value">{{ candidates.历史用量.pending_count }} 笔</strong>
        </article>
      </div>

      <p class="review-note" data-testid="same-name-note">{{ candidates.同名田块提示 }}</p>

      <div v-if="candidates.复查冲突" class="review-alert" data-testid="recheck-conflict">
        <strong>复测冲突：</strong>
        复测氮值 {{ candidates.复查冲突.复测氮值 }} 超过复核线 {{ candidates.复查冲突.复核线 }}，
        复查单 {{ candidates.复查冲突.复核单号 }} 未完成。
        新申请须先复核，不能再借用旧值 {{ candidates.复查冲突.原采用氮值 }}。
      </div>

      <h3>同名田块登记</h3>
      <div class="table-scroll"><table class="data-table">
        <thead><tr><th>登记 id</th><th>田块编号</th><th>面积亩</th><th>承包农户</th><th>备注说明</th><th>定位</th></tr></thead>
        <tbody>
          <tr v-for="field in candidates.田块登记" :key="field.id" :data-selected="String(field.id) === fieldId">
            <td>{{ field.id }}</td>
            <td>{{ field.田块编号 }}</td>
            <td>{{ field.面积亩 }}</td>
            <td>{{ field.承包农户 }}</td>
            <td>{{ field.备注说明 }}</td>
            <td>
              <button class="link" type="button" :data-testid="`pick-field-${field.id}`" @click="pickField(field)">
                选定此登记
              </button>
            </td>
          </tr>
        </tbody>
      </table></div>

      <h3>候选测土（按采样日期）</h3>
      <div class="table-scroll"><table class="data-table" data-testid="candidate-table">
        <thead>
          <tr><th>采样日期</th><th>样本编号</th><th>氮含量</th><th>磷含量</th><th>登记编号</th><th>备注说明</th><th>采用</th></tr>
        </thead>
        <tbody>
          <tr v-for="soil in candidates.候选测土" :key="soil.id" :data-testid="`soil-${soil.登记编号}`">
            <td>{{ soil.采样日期 }}</td>
            <td>{{ soil.样本编号 }}</td>
            <td>{{ soil.氮含量 }}</td>
            <td>{{ soil.磷含量 }}</td>
            <td>{{ soil.登记编号 }}</td>
            <td>{{ soil.备注说明 }}</td>
            <td>
              <button class="link" type="button" :data-testid="`adopt-${soil.登记编号}`" @click="adopt(soil)">
                开具采用单
              </button>
            </td>
          </tr>
          <tr v-if="!candidates.候选测土.length">
            <td colspan="7" class="empty-state">该采样日期没有测土记录</td>
          </tr>
        </tbody>
      </table></div>

      <h3>样本核实（同一样本多次采样）</h3>
      <p v-for="sample in candidates.样本" :key="sample.样本编号" class="review-note" data-testid="sample-unit">
        样本 {{ sample.样本编号 }}：采样 {{ sample.采样次数 }} 次，氮值序列 {{ sample.氮值序列.join(' → ') }}
      </p>

      <h3>历史用量核实</h3>
      <div class="table-scroll"><table class="data-table" data-testid="history-usage">
        <thead><tr><th>施肥日期</th><th>肥料种类</th><th>用量公斤</th><th>状态</th><th>采用单号</th><th>配方氮值</th><th>田块范围</th></tr></thead>
        <tbody>
          <tr v-for="row in candidates.历史用量.records" :key="row.id">
            <td>{{ row.施肥日期 }}</td>
            <td>{{ row.肥料种类 }}</td>
            <td>{{ row.用量公斤 }}</td>
            <td>{{ row.status }}</td>
            <td>{{ row.采用单号 }}</td>
            <td>{{ row.配方氮值 }}</td>
            <td>{{ row.田块范围 }}</td>
          </tr>
          <tr v-if="!candidates.历史用量.records.length">
            <td colspan="7" class="empty-state">该田块暂无历史用量</td>
          </tr>
        </tbody>
      </table></div>
      <p class="review-note">
        已确认合计 {{ candidates.历史用量.confirmed_kg }} 公斤；
        另有 {{ candidates.历史用量.pending_count }} 笔待确认（{{ candidates.历史用量.pending_kg }} 公斤）结果未知，未计入合计。
      </p>
    </template>

    <template v-if="adoptions.length">
      <h3>配方采用单（施肥岗凭单施用）</h3>
      <div class="table-scroll"><table class="data-table" data-testid="adoption-table">
        <thead>
          <tr><th>采用单号</th><th>田块编号</th><th>采样日期</th><th>采用氮值</th><th>采用依据</th><th>采用范围</th><th>锁定用量</th><th>状态</th><th>下一步</th></tr>
        </thead>
        <tbody>
          <tr v-for="row in adoptions" :key="row.id" :data-testid="`adoption-${row.采用单号}`">
            <td>{{ row.采用单号 }}</td>
            <td>{{ row.田块编号 }}</td>
            <td>{{ row.采样日期 }}</td>
            <td>{{ row.采用氮值 }}</td>
            <td>{{ row.采用依据 }}</td>
            <td>{{ row.采用范围 }}</td>
            <td>{{ row.锁定用量公斤 }}</td>
            <td>{{ row.status }}</td>
            <td>
              <button class="link" type="button" :data-testid="`select-${row.采用单号}`" @click="selectAdoption(row)">
                选为施肥入口
              </button>
              <button
                v-if="row.status === '已受理'"
                class="link"
                type="button"
                :data-testid="`suspend-${row.采用单号}`"
                @click="suspend(row)"
              >
                暂停并复核
              </button>
              <button
                v-if="row.status === '已受理'"
                class="link"
                type="button"
                :data-testid="`continue-${row.采用单号}`"
                @click="proceed(row)"
              >
                原范围办完
              </button>
              <span v-if="row.status === '已暂停'">已收回原资格</span>
            </td>
          </tr>
        </tbody>
      </table></div>
    </template>

    <form v-if="activeAdoption" class="filter-bar" data-testid="fertilize-entry" @submit.prevent="submitUse">
      <label class="filter-item">
        <span>采用单号</span>
        <input v-model="useForm.adoptionNo" data-testid="use-adoption-no" />
      </label>
      <label class="filter-item">
        <span>田块范围</span>
        <input v-model="useForm.scope" data-testid="use-scope" />
      </label>
      <label class="filter-item">
        <span>用量公斤</span>
        <input v-model="useForm.amount" data-testid="use-amount" />
      </label>
      <button class="btn primary" data-testid="submit-use" type="submit" :disabled="submitting">
        {{ submitting ? '提交中…' : '提交实际用肥' }}
      </button>
      <button class="btn" data-testid="recall-trace" type="button" @click="trace(useForm.adoptionNo)">
        按原编号恢复
      </button>
    </form>

    <template v-if="traceResult">
      <h3>原编号追溯（{{ traceResult.采用单号 }}）</h3>
      <div class="trace-grid" data-testid="trace-result">
        <article class="trace-card">
          <h4>原采用凭据</h4>
          <dl>
            <template v-for="(value, key) in traceResult.原采用凭据" :key="key">
              <dt>{{ key }}</dt><dd>{{ value || '—' }}</dd>
            </template>
          </dl>
        </article>
        <article class="trace-card">
          <h4>实际施肥范围</h4>
          <dl>
            <template v-for="(value, key) in traceResult.实际施肥范围" :key="key">
              <dt>{{ key }}</dt><dd>{{ value || '—' }}</dd>
            </template>
          </dl>
        </article>
        <article class="trace-card">
          <h4>需要复核的新结果</h4>
          <dl v-if="traceResult.需要复核的新结果">
            <template v-for="(value, key) in traceResult.需要复核的新结果" :key="key">
              <dt>{{ key }}</dt><dd>{{ value || '—' }}</dd>
            </template>
          </dl>
          <p v-else class="review-note">无复查单</p>
        </article>
      </div>
      <p class="review-note" data-testid="trace-count">
        同一采用单号施肥笔数：{{ traceResult.同一采用单号施肥笔数 }}
      </p>
    </template>

    <template v-if="ledger.length">
      <h3>复查台账</h3>
      <div class="table-scroll"><table class="data-table" data-testid="recheck-ledger">
        <thead>
          <tr><th>复核单号</th><th>田块</th><th>原采用单号</th><th>原采用氮值</th><th>复测氮值</th><th>复核线</th><th>状态</th><th>处理</th><th>采用依据</th></tr>
        </thead>
        <tbody>
          <tr v-for="row in ledger" :key="row.id">
            <td>{{ row.复核单号 }}</td>
            <td>{{ row.田块编号 }}</td>
            <td>{{ row.原采用单号 }}</td>
            <td>{{ row.原采用氮值 }}</td>
            <td>{{ row.复测氮值 }}</td>
            <td>{{ row.复核线 }}</td>
            <td>{{ row.status }}</td>
            <td>{{ row.处理 }}</td>
            <td>{{ row.采用依据 }}</td>
          </tr>
        </tbody>
      </table></div>
    </template>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import {
  continueAdoption,
  fetchAdoptions,
  fetchCandidates,
  fetchRecheckLedger,
  fetchTrace,
  issueAdoption,
  submitFertilize,
  suspendAdoption,
} from '@/api/soil-service'

type Json = Record<string, any>

const fieldCode = ref('B6')
const sampleDate = ref('')
const fieldId = ref('')
const loading = ref(false)
const submitting = ref(false)
const errorMessage = ref('')
const candidates = ref<Json | null>(null)
const adoptions = ref<Json[]>([])
const ledger = ref<Json[]>([])
const traceResult = ref<Json | null>(null)
const activeAdoption = ref<Json | null>(null)
const useForm = ref({ adoptionNo: '', scope: '', amount: '' })

async function runFilter() {
  loading.value = true
  errorMessage.value = ''
  traceResult.value = null
  try {
    candidates.value = await fetchCandidates({
      fieldCode: fieldCode.value.trim(),
      sampleDate: sampleDate.value || undefined,
      fieldId: fieldId.value ? Number(fieldId.value) : null,
    })
    await refreshLists()
  } catch (error) {
    candidates.value = null
    errorMessage.value = error instanceof Error ? error.message : '测土筛选失败'
  } finally {
    loading.value = false
  }
}

async function refreshLists() {
  const code = fieldCode.value.trim()
  try {
    const [adoptionPage, ledgerPage] = await Promise.all([
      fetchAdoptions(code),
      fetchRecheckLedger(code),
    ])
    adoptions.value = adoptionPage.items ?? []
    ledger.value = ledgerPage.items ?? []
  } catch {
    // 列表刷新失败不覆盖主流程结果，保留原有错误提示。
  }
}

function selectAdoption(row: Json) {
  activeAdoption.value = row
  useForm.value = {
    adoptionNo: row.采用单号,
    scope: row.采用范围,
    amount: row.锁定用量公斤 || '',
  }
}

function pickField(field: Json) {
  fieldId.value = String(field.id)
}

async function adopt(soil: Json) {
  errorMessage.value = ''
  if (!fieldId.value && (candidates.value?.同名田块数 ?? 0) > 1) {
    errorMessage.value = '该田块编号有多条同名登记，请先在上表「选定此登记」再开具采用单'
    return
  }
  try {
    const result = await issueAdoption({
      田块编号: fieldCode.value.trim(),
      采样日期: soil.采样日期,
      测土登记编号: soil.登记编号,
      田块登记id: fieldId.value || undefined,
    })
    if (!result.ok) throw new Error(result.message)
    await refreshLists()
    const issued = adoptions.value.find((row) => row.采用单号 === result.entry?.采用单号)
    if (issued) selectAdoption(issued)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '采用单开具失败'
  }
}

/** 原范围办完：主管放行已受理的原单，再进入施肥入口。 */
async function proceed(row: Json) {
  errorMessage.value = ''
  try {
    await continueAdoption(row.采用单号)
    await refreshLists()
    selectAdoption(row)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '放行失败'
  }
}

async function suspend(row: Json) {
  errorMessage.value = ''
  try {
    const result = await suspendAdoption(row.采用单号, { 未施用确认: '是', 料袋交回: '是' })
    if (!result.ok) throw new Error(result.message)
    await refreshLists()
    selectAdoption(adoptions.value.find((item) => item.采用单号 === row.采用单号) || row)
    await trace(row.采用单号)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '暂停复核失败'
  }
}

async function submitUse() {
  if (!activeAdoption.value) return
  submitting.value = true
  errorMessage.value = ''
  try {
    const result = await submitFertilize(useForm.value.adoptionNo, {
      田块范围: useForm.value.scope,
      用量公斤: useForm.value.amount,
    })
    if (!result.ok) throw new Error(result.message)
    await refreshLists()
    await trace(useForm.value.adoptionNo)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '实际用肥提交失败'
  } finally {
    submitting.value = false
  }
}

async function trace(key: string) {
  errorMessage.value = ''
  try {
    traceResult.value = await fetchTrace(key)
  } catch (error) {
    traceResult.value = null
    errorMessage.value = error instanceof Error ? error.message : '追溯失败'
  }
}

onMounted(runFilter)
</script>
