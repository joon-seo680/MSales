// 기회 목록의 열 정의. 순서는 예전 앱(3001)의 기회 목록과 같다 (계산은 listCalc.js)
import { fmtDateSf } from '../time'
import { moneySf } from './common'
import { textOf } from './listCalc'

export const ownerOf = (o) => o.owner_name ?? o.sf_owner_name ?? ''

export const COLUMNS = [
  { key: 'name', label: '기회 이름', type: 'text', text: (o) => o.name },
  { key: 'customer', label: '업체명', type: 'text', text: (o) => o.customer_name },
  { key: 'stage', label: '단계', type: 'pick', text: (o) => o.stage_label, sort: (o) => ['prospecting', 'proposal', 'quote', 'negotiation', 'won', 'lost'].indexOf(o.stage) },
  // 환산하지 않으므로 통화끼리 모은 뒤 금액 순
  { key: 'amount', label: '금액', type: 'text', text: (o) => moneySf(o.amount, o.currency), sort: (o) => `${o.currency} ${o.amount.toFixed(2)}` },
  { key: 'probability', label: '확률', type: 'text', text: (o) => `${o.probability}%`, sort: (o) => o.probability },
  { key: 'close_date', label: '예상 마감일', type: 'date', day: (o) => o.close_date ?? '', text: (o) => fmtDateSf(o.close_date), sort: (o) => o.close_date ?? '' },
  { key: 'owner', label: '소유자', type: 'pick', text: ownerOf },
]

// 검색: 모든 열 + 화면에 없는 연락처·경로·다음 할 일
export const haystack = (o) => textOf(COLUMNS, o, [o.contact_name, o.source, o.next_step, String(o.amount)])
