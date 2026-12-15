import { moneys } from './common'

// 가로 막대 (한 계열). 값은 막대 옆에 그대로 적는다. 통화가 섞이면 더하지 않고 고른 기준(건수 또는 한 통화)만 막대로 그린다
// groups: [{label, count, amount: {통화: 금액}}], by: 'count' | 통화 코드
export function Bars({ groups, by = 'count', limit = 12, onPick }) {
  const val = (g) => (by === 'count' ? g.count : g.amount[by] ?? 0)
  const shown = groups.slice(0, limit)
  const max = Math.max(1, ...groups.map((g) => Math.abs(val(g))))
  const text = (g) => (by === 'count' ? `${g.count.toLocaleString()}건` : moneys({ [by]: val(g) }))
  return (
    <div className="space-y-2">
      {shown.map((g) => {
        const full = `${g.label}: ${g.count.toLocaleString()}건${Object.keys(g.amount ?? {}).length ? ` · ${moneys(g.amount)}` : ''}`
        return (
          <div key={g.label} title={full} className={`group flex items-center gap-3 text-[13px] ${onPick ? 'cursor-pointer' : ''}`} onClick={onPick ? () => onPick(g) : undefined}>
            <div className="w-[34%] max-w-[180px] flex-none truncate">{g.label}</div>
            <div className="h-4 min-w-0 flex-1"><div className="h-full rounded-r transition group-hover:brightness-90" style={{ width: `${(Math.max(0, val(g)) / max) * 100}%`, minWidth: val(g) > 0 ? 3 : 0, background: 'var(--info)' }} /></div>
            <div className="w-auto flex-none whitespace-nowrap text-right font-mono text-[12.5px]" style={{ color: 'var(--text-muted)' }}>{text(g)}</div>
          </div>
        )
      })}
      {groups.length > limit && <p className="text-[12px]" style={{ color: 'var(--text-faint)' }}>앞의 {limit}개만 그렸습니다. 나머지 {groups.length - limit}개는 표에서 보세요.</p>}
    </div>
  )
}
