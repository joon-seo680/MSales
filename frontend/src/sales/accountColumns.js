// 계정 목록의 열 정의. 순서는 Salesforce '모든 계정' 목록과 같다 (계산은 listCalc.js)
import { fmtDateSf, fmtDateTimeSf, kstDate, timeMs } from '../time'
import { textOf } from './listCalc'

export const ownerFull = (r) => r.owner_name ?? r.sf_owner_name ?? ''
// Salesforce 목록처럼 성을 뺀 이름: John Doe → John, 홍길동 → 길동
const given = (r) => {
  const n = ownerFull(r).trim()
  return /^[가-힣]{3,4}$/.test(n) ? n.slice(1) : n.split(' ')[0]
}

export const COLUMNS = [
  { key: 'record_type', label: '계정 레코드 유형', wrap: true, type: 'pick', text: (r) => r.record_type },
  { key: 'name', label: '업체명', type: 'text', text: (r) => r.name },
  { key: 'country', label: '국가', type: 'text', suggest: true, text: (r) => r.country_label },
  { key: 'owner_alias', label: '계정 소유자 별칭', wrap: true, type: 'pick', text: given },
  { key: 'updated_at', label: '최종 수정 일자', wrap: true, type: 'date', day: (r) => kstDate(r.updated_at), text: (r) => fmtDateTimeSf(r.updated_at), sort: (r) => timeMs(r.updated_at) },
  { key: 'division', label: '사업부', type: 'pick', text: (r) => r.division },
  { key: 'last_activity', label: '마지막 활동', wrap: true, type: 'date', day: (r) => r.last_activity ?? '', text: (r) => fmtDateSf(r.last_activity), sort: (r) => r.last_activity ?? '' },
  { key: 'owner', label: '소유자 이름', wrap: true, type: 'pick', text: given },
  { key: 'employees', label: '직원 수', type: 'text', text: (r) => (r.employees == null ? '' : Number(r.employees).toLocaleString()), sort: (r) => r.employees ?? '' },
]

// 검색: 모든 열 + 화면에 없는 소유자 전체 이름·정식 상호·사업자번호·전화·이메일·업종
export const haystack = (r) => textOf(COLUMNS, r, [r.country_terms, ownerFull(r), r.legal_name, r.biz_no, r.ceo, r.phone, r.email, r.industry])
