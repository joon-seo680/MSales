import { useEffect, useState } from 'react'
import { api, fmtDateTime } from '../api'
import ResetButton from '../components/ResetButton'
import Pager, { usePaged } from '../components/Pager'

const ENTITIES = {
  material: '자재', bom: 'BOM', user: '사용자', supplier: '거래처', warehouse: '창고', po: '발주서', receipt: '입고', stock: '재고',
  import: '수입건', import_cost: '수입부대비용', purchase_closing: '매입마감', approval_doc: '품의서', mo: '생산지시', production_result: '생산실적', costing: '결산',
}
const ACTIONS = {
  create: '등록', update: '수정', approve: '승인', copy: '복사', activate: '재사용', deactivate: '사용중지',
  password_change: '비밀번호 변경', password_reset: '비밀번호 재설정', login_locked: '로그인 실패로 잠김',
  request: '승인요청', reject: '반려', cancel: '취소', close: '마감', reopen: '마감취소', send: '발송',
  adjust: '재고조정', transfer: '창고이동',
  add_receipt: '입고추가', remove_receipt: '입고제외', update_items: '중량·부피 수정', void: '무효',
  delete: '삭제', allocate: '배부조정', auto_allocate: '자동배부', confirm: '원가확정', unconfirm: '확정취소',
  complete: '생산완료', refresh_bom: 'BOM 갱신', calculate: '총평균 계산',
}

const pretty = (json) => {
  if (!json) return ''
  try {
    return Object.entries(JSON.parse(json))
      .map(([k, v]) => `${k}: ${typeof v === 'object' && v !== null ? JSON.stringify(v) : v ?? ''}`)
      .join('\n')
  } catch {
    return json
  }
}

export default function Logs() {
  const [entity, setEntity] = useState('')
  const [rows, setRows] = useState([])
  const pg = usePaged(rows)

  useEffect(() => {
    api('/logs', { params: { entity } }).then(setRows)
  }, [entity])

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3">
        <h1>변경이력</h1>
        <select className="input w-36" value={entity} onChange={(e) => setEntity(e.target.value)}>
          <option value="">전체</option>
          {Object.entries(ENTITIES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <ResetButton onClick={() => setEntity('')} />
      </div>
      <div className="card overflow-x-auto p-0">
        <table className="table">
          <thead>
            <tr><th>일시</th><th>처리자</th><th>대상</th><th>작업</th><th>변경 전</th><th>변경 후</th><th>사유</th></tr>
          </thead>
          <tbody>
            {pg.rows.map((l) => (
              <tr key={l.id} className="align-top">
                <td className="whitespace-nowrap text-xs">{fmtDateTime(l.created_at)}</td>
                <td>{l.user_name}</td>
                <td>{ENTITIES[l.entity] ?? l.entity} #{l.entity_id}</td>
                <td>{ACTIONS[l.action] ?? l.action}</td>
                <td className="max-w-xs whitespace-pre-wrap break-all text-xs text-slate-500">{pretty(l.before)}</td>
                <td className="max-w-xs whitespace-pre-wrap break-all text-xs">{pretty(l.after)}</td>
                <td>{l.reason}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <Pager pg={pg} />
      </div>
    </div>
  )
}
