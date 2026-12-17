// 리드 목록의 열 정의 (계산은 listCalc.js)
import { fmtDateTimeSf, kstDate, timeMs } from '../time'
import { textOf } from './listCalc'

const STATUS_ORDER = ['new', 'working', 'qualified', 'converted', 'unqualified']
const updated = (r) => r.updated_at ?? r.created_at

export const COLUMNS = [
  { key: 'created_at', label: '작성 일자', type: 'date', day: (r) => kstDate(r.created_at), text: (r) => fmtDateTimeSf(r.created_at), sort: (r) => timeMs(r.created_at) },
  { key: 'company', label: '회사', type: 'text', text: (r) => r.company },
  { key: 'country', label: '국가', type: 'text', suggest: true, text: (r) => r.country },
  { key: 'name', label: '이름', type: 'text', text: (r) => r.name },
  { key: 'source', label: '리드 소스', type: 'pick', text: (r) => r.source },
  { key: 'owner', label: '소유자', type: 'pick', text: (r) => r.owner_name ?? r.sf_owner_name },
  { key: 'status', label: '리드 상태', type: 'pick', text: (r) => r.status_label, sort: (r) => STATUS_ORDER.indexOf(r.status) },
  { key: 'updated_at', label: '최종 수정 일자', type: 'date', day: (r) => kstDate(updated(r)), text: (r) => fmtDateTimeSf(updated(r)), sort: (r) => timeMs(updated(r)) },
  { key: 'is_unread', label: '소유자 읽지 않음', narrow: true, type: 'pick', text: (r) => (r.is_unread ? '읽지 않음' : '읽음'), sort: (r) => (r.is_unread ? 1 : 0) },
]

// 검색: 모든 열 + 화면에 없는 이메일·전화·직책
const SEARCHED = COLUMNS.filter((c) => c.key !== 'is_unread')
export const haystack = (r) => textOf(SEARCHED, r, [r.country_terms, r.email, r.phone, r.mobile, r.title])
