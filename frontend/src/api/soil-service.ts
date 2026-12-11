import { request } from './client'

/** 测土筛选与配方采用链路的接口封装。 */

export type Json = Record<string, any>

async function read<T = Json>(response: Response): Promise<T> {
  const payload = (await response.json()) as T & { detail?: unknown }
  if (!response.ok) {
    const detail = (payload as Json).detail
    throw new Error(typeof detail === 'string' ? detail : '业务处理失败')
  }
  return payload
}

export async function fetchCandidates(params: {
  fieldCode: string
  sampleDate?: string
  fieldId?: number | null
}): Promise<Json> {
  const query = new URLSearchParams({ field_code: params.fieldCode })
  if (params.sampleDate) query.set('sample_date', params.sampleDate)
  if (params.fieldId) query.set('field_id', String(params.fieldId))
  const response = await request(`/api/business/soil-candidates?${query}`)
  return read(response)
}

export async function fetchRevision(fieldCode: string, sampleDate?: string): Promise<Json> {
  const query = new URLSearchParams({ field_code: fieldCode })
  if (sampleDate) query.set('sample_date', sampleDate)
  const response = await request(`/api/business/soil-revision?${query}`)
  return read(response)
}

export async function issueAdoption(values: Json): Promise<Json> {
  const response = await request('/api/business/soil-adoption', {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return read(response)
}

export async function suspendAdoption(adoptionNo: string, values: Json): Promise<Json> {
  const response = await request(`/api/business/soil-adoption/${encodeURIComponent(adoptionNo)}/suspend`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return read(response)
}

export async function continueAdoption(adoptionNo: string): Promise<Json> {
  const response = await request(`/api/business/soil-adoption/${encodeURIComponent(adoptionNo)}/continue`, {
    method: 'POST',
  })
  return read(response)
}

export async function submitFertilize(adoptionNo: string, values: Json): Promise<Json> {
  const response = await request('/api/business/fertilize-submit', {
    method: 'POST',
    body: JSON.stringify({ adoption_no: adoptionNo, values }),
  })
  return read(response)
}

export async function fetchTrace(key: string): Promise<Json> {
  const response = await request(`/api/business/soil-trace/${encodeURIComponent(key)}`)
  return read(response)
}

export async function fetchRecheckLedger(fieldCode?: string): Promise<Json> {
  const query = fieldCode ? `?field_code=${encodeURIComponent(fieldCode)}` : ''
  const response = await request(`/api/business/soil-recheck-ledger${query}`)
  return read(response)
}

export async function fetchAdoptions(fieldCode?: string): Promise<Json> {
  const query = fieldCode ? `?田块编号=${encodeURIComponent(fieldCode)}&size=200` : '?size=200'
  const response = await request(`/api/adoption${query}`)
  return read(response)
}

export async function fetchRechecks(fieldCode?: string): Promise<Json> {
  const query = fieldCode ? `?田块编号=${encodeURIComponent(fieldCode)}&size=200` : '?size=200'
  const response = await request(`/api/recheck${query}`)
  return read(response)
}
